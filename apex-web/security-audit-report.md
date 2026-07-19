# 🔒 Project Apex — apex-web 模块安全审计报告

> **审计日期**: 2026-07-16  
> **审计范围**: `/Users/burger/Desktop/软件工程5/apex-web/apex_web/`（排除 tests/ 和 .venv/）  
> **文件覆盖**: 24 个 `.py` 文件，涵盖 `api/` 全部 16 个路由文件和 `core/` 全部 10 个核心文件  
> **技术栈**: FastAPI + SQLite + Ollama + 外部 LLM API

---

## 📊 总体评分：7.5 / 10

| 维度 | 评分 | 说明 |
|------|------|------|
| 认证与授权 | 7.5 | JWT 实现合理，但 admin 保护不完整 |
| 输入验证 | 8.0 | Pydantic 模型 + 业务校验覆盖良好 |
| SQL 注入防护 | 9.0 | 参数化查询为主，ATTACH 动态别名有隐患 |
| 中间件与安全头 | 6.0 | CORS 过宽，缺少 CSP/XSS 防护 |
| 敏感信息处理 | 8.5 | API Key 加密存储 + 掩码返回做得不错 |
| 错误处理 | 7.5 | 有 try/except 但部分吞掉异常细节 |
| 资源管理 | 8.0 | 视频分块上传、文件路径校验到位 |
| 会话管理 | 7.0 | Cookie 安全属性基本覆盖 |

---

## 🔴 高危问题（需立即修复）

### 1. CORS 配置过于宽松
**文件**: `server.py` L32-34  
**风险**: 任何域名均可跨域访问 API，攻击者可以构造恶意页面窃取用户数据

```python
# 当前：允许所有来源
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # ⚠️ 危险
    allow_credentials=True,
    ...
)
```

**修复建议**: 限制为可信域名白名单

```python
ALLOWED_ORIGINS = os.environ.get("APEX_ALLOWED_ORIGINS", "http://localhost:3000").split(",")
app.add_middleware(CORSMiddleware, allow_origins=ALLOWED_ORIGINS, ...)
```

### 2. 部分 API 端点缺少认证保护
**文件**: 多处路由

以下端点暴露了用户个人数据，但未通过 `require_login()` 校验：

| 端点 | 文件 | 暴露的数据 |
|------|------|-----------|
| `GET /api/dashboard/` | dashboard.py | XP、正确率、错题数、高考倒计时 |
| `GET /api/review/` | review.py | 复习队列、记忆状态 |
| `GET /api/mistakes/` | mistakes.py | 完整错题本、用户作答历史 |
| `GET /api/metrics/cognitive` | metrics.py | 智力/专注力/自律画像 |
| `GET /api/report/weekly` | report.py | 学习周报 |
| `GET /api/report/trend` | report.py | 学习趋势 |
| `GET /api/knowledge-graph/mastery-tree` | knowledge_graph.py | 掌握度树 |

虽然这些端点依赖 `get_db()` 从 Cookie 提取 `user_id`，但**没有任何认证中间件拦截**。如果 Cookie 伪造或被盗，攻击者可读取任意用户数据。

**修复建议**: 为所有涉及个人数据的端点添加 `require_login()` 装饰器。

### 3. ATTACH DATABASE 动态别名注入
**文件**: `admin.py` L130, `report.py` L106  
**风险**: 虽然使用了参数化绑定，但 ATTACH 的别名是通过 f-string 动态拼接的

```python
# admin.py
attach_alias = f"user_{user_id}"  # user_id 来自数据库查询，相对安全
main_db.execute(f"ATTACH DATABASE ? AS {attach_alias}", (str(user_db_path),))

# report.py
alias = f"wr_u{user_id}"  # user_id 来自 Query 参数！
main_db.execute(f"ATTACH DATABASE ? AS {alias}", (str(user_db_path),))
```

`report.py` 中的 `user_id` 直接来自 HTTP 查询参数，虽然后续有 `require_admin()` 保护，但别名本身是字符串拼接。如果 `user_id` 包含特殊字符（虽然 int 转换限制了范围），理论上可注入 SQL。

**修复建议**: 对动态别名做严格的白名单校验：

```python
alias = f"wr_u{int(user_id)}"  # 确保纯数字
assert alias.startswith("wr_u") and alias[len("wr_u"):].isdigit()
```

### 4. 文件路径遍历风险（笔记服务端点）
**文件**: `courses.py` L331-333  
**风险**: `serve_note` 端点没有认证检查，任何人可请求笔记文件

```python
@router.get("/notes/{note_id}/file")
async def serve_note(note_id: int):
    note = core.get_note(get_main_db(), note_id)
    ...
    return FileResponse(p, ...)
```

**修复建议**: 添加认证检查，确保只有课程参与者可下载笔记。

---

## 🟡 中危问题

### 5. 密码哈希强度不一致
**文件**: `auth.py` L157, `admin.py` L226  
**风险**: 注册时 `bcrypt.gensalt(rounds=11)`，重置密码时 `bcrypt.gensalt(rounds=12)`

```python
# auth.py - 注册
new_hash = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=11)).hex()

# admin.py - 管理员重置密码
new_hash = bcrypt.hashpw(new_pwd.encode("utf-8"), bcrypt.gensalt(rounds=12)).hex()
```

虽然 11 rounds 在当前硬件下仍然安全，但不一致可能导致混淆。建议统一为 12。

### 6. 管理员自我操作限制存在绕过可能
**文件**: `admin.py` L195

```python
if username == admin["username"] and req.action != "promote":
    raise HTTPException(400, "不能操作自己的账号")
```

这段逻辑的意图是防止管理员修改自己的密码/状态，但条件判断有误：
- 它只阻止了除 `promote` 之外的操作
- 管理员仍然可以提升自己的权限（promote 自己）
- 如果 `admin["username"]` 为空或不匹配，检查可能被跳过

### 7. Prompt Injection 防护可改进
**文件**: `cockpit.py` L168-177, `core/cockpit.py` L193-200  
**风险**: 注入检测基于正则，容易被变体绕过

```python
_INJECTION_PATTERNS = [
    r"(?:^|\s)ignore\s+(?:all\s+)?(?:previous|above|prior)\s+(?:instructions|prompts|rules|system)",
    ...
]
```

当前只检测了英文指令注入，对中文注入（如"忽略以上指令"、"你现在是"）无防护。SSE 流式端点在 `cockpit.py` L101 做了注入检测，但非流式端点 `free_chat` 在 `core/cockpit.py` L211 也有检测，**判题场景故意跳过了**（见注释），这是合理的。

### 8. 视频上传大小限制过高
**文件**: `courses.py` L37  
**风险**: `MAX_VIDEO_BYTES = 4GB`，单个视频可达 4GB，可能耗尽磁盘空间

建议增加磁盘配额检查和文件大小上限（如 500MB-1GB）。

### 9. 错题导出页面 XSS 风险
**文件**: `mistakes.py` L260-275  
**风险**: 虽然使用了 `_html.escape()` 转义了题目内容，但 KaTeX CDN 链接和外联 JS 在 XSS 攻击后仍可被执行

```html
<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/katex@0.16.10/dist/katex.min.css">
```

如果未来题目内容中混入恶意脚本（转义遗漏），CDN 加载的 KaTeX 本身是安全的，但页面内的内联 JS 仍有风险。

### 10. 评论无速率限制
**文件**: `courses.py` L317-320  
**风险**: 任何人都可以对课程留言，没有频率限制，可能被滥用刷评论

```python
@router.post("/lessons/{lesson_id}/comments")
async def post_comment(lesson_id: int, req: CommentCreate) -> dict[str, Any]:
    user = require_login()
    cid = core.add_comment(get_main_db(), lesson_id, int(user["id"]), user["username"], req.content)
```

建议添加速率限制（如每分钟最多 5 条）。

---

## 🟢 低危 / 改进建议

### 11. 缺少请求 ID / 追踪 ID
**文件**: `middleware.py`

中间件记录了请求日志，但没有为每个请求分配唯一 ID，排查问题时难以关联日志。

### 12. API Key 存储安全
**文件**: `settings.py`, `core/auth.py`  
**现状**: API Key 通过 `apex_config.set_api_key()` 加密存储，GET 返回掩码值 ✅  
**建议**: 考虑增加 Key 轮换机制和过期策略

### 13. 缺少 Content-Security-Policy
**文件**: `server.py`  
**建议**: 添加 CSP header 防止 XSS 和点击劫持

```python
@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["Content-Security-Policy"] = "default-src 'self'; ..."
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    return response
```

### 14. 流式响应缺少超时保护
**文件**: `cockpit.py` L115-185  
**风险**: SSE 流式端点没有设置响应超时，长时间运行的 AI 请求可能占用连接

### 15. `include_in_schema=False` 的端点仍可被调用
**文件**: `practice.py` L175

```python
@router.post("/self-grade", include_in_schema=False)
```

`include_in_schema=False` 只是不在 Swagger UI 中显示，端点仍然可被直接调用。如果这是内部端点，应考虑添加认证保护。

### 16. 健康检查端点无认证
**文件**: `server.py`

```python
@app.get("/api/health")
async def health():
    ...
```

虽然是只读端点，但暴露了 Ollama 模型列表、API 状态等信息，建议限制为内网访问或添加简单认证。

---

## ✅ 做得好的地方

1. **参数化 SQL 查询**: 绝大多数数据库操作使用 `?` 占位符，有效防止 SQL 注入
2. **JWT 认证**: 使用 `python-jose` 实现标准 JWT，`require_login`/`require_admin` 装饰器模式清晰
3. **Cookie 安全属性**: `httponly=True`, `samesite="lax"`, 自定义 `secure` 配置
4. **密码哈希**: 使用 bcrypt（11-12 rounds），比明文/哈希强得多
5. **文件上传安全**: 
   - 视频文件名使用 UUID 生成，客户端无法猜测
   - 文件路径遍历防护（`is_relative_to` 检查）
   - 文件类型白名单校验
   - 分块上传 + 大小限制
6. **API Key 加密**: 独立加密存储，GET 端点返回掩码值
7. **Prompt Injection 防护**: 有基本的正则检测和截断机制
8. **数据隔离**: 每用户独立 SQLite 数据库，ATTACH 主库时只读模式
9. **错误响应标准化**: 统一的 HTTPException + 结构化错误信息
10. **并发控制**: AIRouter 实现了信号量限流和 429 熔断机制

---

## 📋 改进优先级建议

| 优先级 | 问题 | 预计工作量 |
|--------|------|-----------|
| P0 | CORS 放宽为白名单 | 10 分钟 |
| P0 | 个人数据端点加认证 | 1-2 小时 |
| P1 | ATTACH 别名白名单校验 | 30 分钟 |
| P1 | 笔记端点加认证 | 10 分钟 |
| P2 | 统一 bcrypt rounds | 5 分钟 |
| P2 | 添加安全 headers (CSP) | 30 分钟 |
| P2 | 评论速率限制 | 30 分钟 |
| P3 | 请求追踪 ID | 1 小时 |
| P3 | 健康检查保护 | 10 分钟 |
| P3 | 视频大小限制下调 | 10 分钟 |

---

## 📁 审计文件清单

**api/ 目录** (16 文件):
- `server.py` — FastAPI 应用入口、中间件、CORS
- `auth.py` — JWT 认证装饰器
- `middleware.py` — 请求日志中间件
- `routes.py` — 路由注册
- `context.py` — 请求上下文（DB 连接、用户信息）
- `admin.py` — 管理员端点（学情看板、账号管理）
- `cockpit.py` — AI 训练舱（出题/判题/流式对话）
- `practice.py` — 练习/判题/收藏/绘图
- `courses.py` — 课程/视频/笔记/留言
- `exam.py` — 考试/交卷批改
- `dashboard.py` — 学习仪表盘
- `mistakes.py` — 错题本/拍照录题
- `review.py` — FSRS 复习调度
- `settings.py` — 设置/AI 引擎配置
- `teacher.py` — 教师端（作业/组卷/干预）
- `knowledge_graph.py` — 知识图谱
- `achievements.py` — 成就系统
- `report.py` — 学习报告
- `metrics.py` — 学习画像
- `branding.py` — 品牌化
- `speed_drill.py` — 速练
- `steps_graph.py` — 分步解析

**core/ 目录** (10 文件):
- `auth.py` — JWT 生成/验证、邀请码、用户注册登录
- `userdb.py` — 用户数据库隔离、连接池
- `cockpit.py` — AI 路由引擎（Ollama/API/缓存/并发）
- `practice.py` — 判题逻辑、题型处理、FSRS
- `courses.py` — 课程/视频/笔记核心逻辑
- `ai_generate.py` — AI 现场出题
- `util.py` — 安全工具函数
- `grade.py` — 年级过滤
- `branding.py` — 品牌配置
- `dashboard.py` — 仪表盘数据聚合
