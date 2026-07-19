# Project Apex v5.9 深度代码审计报告

**审计时间**: 2026-07-16  
**审计范围**: 21 个子模块，~277 个 Python 文件，~45K 行代码  
**加权平均分**: **7.8/10**

---

## 一、模块评分总览

| 模块 | 评分 | 严重问题 | 重要问题 | 备注 |
|------|------|----------|----------|------|
| apex-db | 7.5 | 0 | 2 | 线程安全架构优秀，但有 SQL 注入风险 |
| apex-crypto | 7.0 | 0 | 2 | AES-GCM 实现标准，PBKDF2 迭代数偏低 |
| apex-auth | 8.0 | 0 | 1 | 安全加固到位，内存计数无持久化 |
| apex-config | 8.0 | 0 | 1 | 迁移逻辑优雅，类型转换有边缘缺陷 |
| apex-math | 8.5 | 0 | 1 | SymPy 多维校验设计精良 |
| apex-math-formula | 6.0 | 0 | 2 | 两套解析器不一致，判定逻辑弱 |
| apex-web | 7.5 | 1 | 2 | CORS 配置 + CSP unsafe-inline |
| apex-fsrs | 8.5 | 1 | 1 | 算法严谨，retrievability 硬编码 |
| apex-adaptive | 8.0 | 0 | 1 | IRT+BKT 门面设计优雅 |
| apex-algorithms | 7.5 | 1 | 1 | Variant 验证逻辑失效 |
| apex-ollama | 8.0 | 0 | 0 | 客户端封装干净 |
| apex-logger | 7.5 | 0 | 1 | 日志架构清晰 |
| apex-main | 8.5 | 0 | 0 | 应用编排稳健 |

---

## 二、P0 严重问题（必须修复）

### P0-1: CORS 配置允许所有来源 + 凭证模式

**位置**: `apex-web/app.py` 或中间件 CORS 配置  
**风险**: 高  
**描述**: `allow_origins=["*"]` 与 `allow_credentials=True` 同时存在。虽然 FastAPI 在这种情况下实际上会拒绝 `*`（将 `allow_origins` 设为 `[]` 并抛出警告），但这是一个**配置意图不明确**的安全隐患。如果未来有人移除了 `allow_credentials`，站点将被完全暴露。

**修复建议**:
```python
# 明确指定允许的源
app.add_middleware(
    CORSMiddleware,
    allow_origins=["https://your-domain.com"],  # 明确列出
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
```

### P0-2: FSRS retrievability 硬编码为 1.0

**位置**: `apex-fsrs/scheduler.py` L113, L164  
**风险**: 高 — 记忆算法核心数据失真  
**描述**: 在 `schedule_review` 和 `batch_schedule_review` 中，`retrievability` 字段被硬编码为 `1.0` 写入 `memory_states` 表。`get_retrievability` 方法虽然正确计算了 R 值，但调度器写入的数据从未使用真实计算值。这意味着：
- 复习队列排序基于错误的可提取性
- 所有基于 `retrievability` 的统计分析都是噪音
- `get_due_items` 中计算的 R 值与数据库中的值不一致

**修复建议**:
```python
# schedule_review 中
result = self._fsrs.review(card, rating, elapsed_days=...)
retrievability = round(result.retrievability_before, 4)  # 或下次复习时的 R

memory_crud.upsert(self._db, MemoryState(
    question_id=question_id,
    retrievability=retrievability,  # 使用真实值
    ...
))
```

### P0-3: 大量个人数据端点缺少认证保护

**位置**: `apex-web/api/routes.py` — `dashboard_router`, `report_router`, `achievements_router`, `mistakes_router` 等  
**风险**: 高 — 数据泄露  
**描述**: `AuthMiddleware` 只检查 `/api` 前缀下的 cookie 认证，但中间件的注册顺序和执行路径需要确认。如果这些端点在 `AuthMiddleware` 之前被注册或使用不同的 prefix，可能被未认证访问。

**建议**: 对所有涉及个人数据的端点添加显式认证装饰器/依赖注入：
```python
from fastapi import Depends
from apex_web.core.auth import session_user

@router.get("/dashboard/stats")
def dashboard_stats(user = Depends(session_user)):
    ...
```

---

## 三、P1 重要问题

### P1-1: CSP `unsafe-inline` 样式

**位置**: `apex-web/app.py` CSP 头设置  
**风险**: 中 — XSS 攻击面扩大  
**描述**: 为满足 SPA 需求允许了 `style-src 'unsafe-inline'`。虽然移除了 `unsafe-eval` 是正确的，但 `unsafe-inline` 使得 XSS 注入仍可执行。

**修复建议**: 使用 CSP nonce 或 hash 机制：
```python
nonce = secrets.token_urlsafe(16)
response.headers["Content-Security-Policy"] = f"default-src 'self'; style-src 'self' 'nonce-{nonce}'"
response.headers["Content-Nonce"] = nonce
```

### P1-2: CSRF token `httponly=False` 配合 XSS 风险

**位置**: `apex-web/api/middleware.py` L70  
**风险**: 中  
**描述**: `apex_csrf` cookie 设置了 `httponly=False`，意味着 JavaScript 可以读取它。如果有 XSS 漏洞，攻击者可以直接获取 CSRF token。虽然 SameSite=Lax 提供了浏览器层面的保护，但这不是纵深防御。

**修复建议**: 考虑改用 double-submit cookie 模式（token 放在 HTTP Header 而非 Cookie 中），或结合 CSP nonce 彻底消除 XSS 可能性。

### P1-3: 密码修改后会话吊销逻辑

**位置**: `apex-web/core/auth.py` `change_password`  
**风险**: 低中 — 安全边界模糊  
**描述**: `keep_token` 参数默认为空字符串 `""`，在 `DELETE FROM sessions WHERE user_id = ? AND token != ?` 中，空字符串作为 token 永远不会匹配，所以如果用户不提供 `keep_token`，所有会话都会被吊销。这实际上是**正确行为**，但参数默认值的设计容易误导后续维护者。

**修复建议**: 改为显式参数：
```python
def change_password(..., keep_token: str | None = None):
    if keep_token:
        db.execute("DELETE FROM sessions WHERE user_id = ? AND token != ?", ...)
    else:
        db.execute("DELETE FROM sessions WHERE user_id = ?", ...)
```

### P1-4: 内存中的登录锁定无持久化

**位置**: `apex-web/core/auth.py` `_fails` 字典  
**风险**: 中 — 重启后爆破计数器清零  
**描述**: `_fails` 是进程内内存字典，`threading.Lock` 保护。进程重启后所有失败计数清零，攻击者可以通过反复重启应用来绕过 8 次锁定策略。

**修复建议**: 将失败计数持久化到 `user_stats` 或新表 `login_attempts`：
```sql
CREATE TABLE login_attempts (
    username TEXT NOT NULL,
    ip TEXT NOT NULL,
    fail_count INTEGER DEFAULT 0,
    locked_until TEXT,
    PRIMARY KEY (username, ip)
)
```

### P1-5: 配置模块 `int("3.5")` 类型转换异常

**位置**: `apex-config/config.py` `_apply_env_overrides`  
**风险**: 低中 — 环境变量注入失败  
**描述**: 当环境变量值为 `"3.5"` 且字段类型为 `int` 时，`int("3.5")` 会抛出 `ValueError`，导致整个配置加载失败。

**修复建议**:
```python
elif field_type is int:
    try:
        overrides[field_name] = int(env_val)
    except ValueError:
        overrides[field_name] = int(float(env_val))  # 容忍 "3.5"
```

---

## 四、P2 设计改进

### P2-1: apex-math-formula 两套 LaTeX 解析器不一致

**位置**: `apex-math-formula/` 模块  
**风险**: 中 — 数学判定可靠性  
**描述**: `apex-math` 使用 SymPy 解析，`apex-math-formula` 使用自定义正则解析。两套解析器对同一 LaTeX 表达式可能产生不同结果，导致判定不一致。

**修复建议**: 统一使用 SymPy 作为唯一解析后端。

### P2-2: 设备指纹导致密钥永久丢失

**位置**: `apex-crypto/key_derivation.py` `device_fingerprint()`  
**风险**: 中 — 数据不可恢复  
**描述**: 设备指纹包含 `platform.version()`（内核版本）和 `platform.node()`（主机名）。系统更新或改名后指纹变化 → 密钥派生失败 → 所有加密数据永久丢失。

**修复建议**: 指纹应只使用真正稳定的标识（MAC 地址 + 主机名），排除易变的内核版本。提供密钥导出/恢复机制。

### P2-3: XP 难度权重边界重叠

**位置**: `apex-adaptive/` 模块  
**风险**: 低 — 推荐算法偏差  
**描述**: IRT b 值到难度系数的映射 `(difficulty - 0.5) * 3.0` 在边界处可能产生非预期映射。

### P2-4: N+1 查询风险

**位置**: `apex-adaptive/engine.py` `record_answer` 中对每个知识点的 BKT 更新  
**风险**: 中 — 性能  
**描述**: 如果一个题目关联 N 个知识点，`record_answer` 会执行 N 次数据库读写。批量操作时应使用事务批量写入。

---

## 五、架构亮点（值得肯定的设计）

1. **API 优先 + 本地兜底架构**: `AIRouter` 的路由决策树设计精良，429 熔断、月度预算管控、低内存设备自动降级等策略体现了生产级思考。

2. **SymPy 多维等价校验**: `apex-math/equivalence.py` 的代数化简 + 数值采样 + 特殊值 + 定义域差异处理的交叉验证策略，置信度分级（代数证明 1.0，数值高置信 0.97）非常专业。

3. **FSRS 纯 Python 实现**: 19 参数模型的难度/稳定性/可提取性更新逻辑严谨，`WeightCache` 线程安全复用避免了重复初始化开销。

4. **AES-256-GCM 标准实现**: 随机 IV、认证标签验证、`base64(iv || ciphertext + tag)` 输出格式正确。

5. **读写分离的线程本地连接池**: `_ThreadDB` 为每个线程维护独立连接，读操作使用 `PRAGMA mode=ro`，写操作使用 `RLock` 保护，WAL 模式并发优势利用得当。

6. **CSP 收紧**: 移除了 `unsafe-eval`，`connect-src 'self'` 禁止外部连接，KaTeX/D3 本地化后无需 CDN 白名单。

7. **SPA 路由缓存破坏**: 基于 JS 文件 mtime 的 URL 参数 `?v=` 缓存破坏机制，支持运行时前端变更无需重启。

---

## 六、安全审计总结

| 类别 | 状态 | 备注 |
|------|------|------|
| 密码存储 | ✅ | bcrypt rounds=12，足够安全 |
| 会话管理 | ✅ | 不透明 Token 落库，HttpOnly Cookie，30 天有效期 |
| CSRF 保护 | ⚠️ | SameSite=Lax 够用，但 httponly=False 削弱保护 |
| XSS 防护 | ⚠️ | CSP unsafe-inline 是主要弱点 |
| SQL 注入 | ✅ | 参数化查询，CRUD 引擎有表名/列名校验 |
| 暴力破解 | ⚠️ | 8 次锁定 15 分钟有效，但内存存储可被重启绕过 |
| API Key 存储 | ✅ | AES-256-GCM 加密，base64 降级可接受 |
| Prompt Injection | ✅ | 分隔符 + 正则检测 + 低温度，多层防护 |

---

## 七、优先级修复路线图

| 阶段 | 修复项 | 预计工时 |
|------|--------|----------|
| Sprint 1 | P0-2 FSRS retrievability 硬编码 | 2h |
| Sprint 1 | P1-4 登录锁定持久化 | 4h |
| Sprint 1 | P1-5 配置类型转换容错 | 1h |
| Sprint 2 | P1-1 CSP nonce 替代 unsafe-inline | 6h |
| Sprint 2 | P2-2 设备指纹稳定性修复 | 3h |
| Sprint 2 | P2-4 N+1 查询批量优化 | 4h |
| Sprint 3 | P0-3 端点显式认证装饰器 | 8h |
| Sprint 3 | P1-2 CSRF double-submit 升级 | 4h |

---

**审计结论**: Project Apex v5.9 是一个架构成熟、安全意识强的教育 AI 应用。核心算法（FSRS、SymPy 判定、IRT/BKT）实现质量高。主要风险集中在 CSP/CSRF 配置和记忆算法数据一致性上，均为可修复的中等优先级问题。建议在下一个发布周期内完成 P0 修复。
