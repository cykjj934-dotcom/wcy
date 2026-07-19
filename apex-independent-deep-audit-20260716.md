# Project Apex v5 — 深度纠察与最优方案报告

**审计日期**: 2026-07-16 13:10  
**审计范围**: 全部 21 个模块，约 35,000+ 行 Python + ~7,500 行前端 JS  
**审计方法**: 代码逐行审查 + 安全分析 + 算法验证 + 架构评审 + API 替代方案评估  

---

## 〇、前审计报告状态

前两次审计报告（2026-07-14/15/16）中发现的部分问题 **已被修复**：

| 前报告问题 | 状态 | 说明 |
|-----------|------|------|
| 2.4 `promote_to_admin` 不检查请求者身份 | ✅ 已修复 | 现通过 `require_admin()` 鉴权中间件 |
| 2.5 密码修改后意外登出 | ✅ 已修复 | 现使用独立 `change_password()` 直接 bcrypt 比对 |
| 1.3 `question_figures` 表缺失 | ✅ 已修复 | 在 `courses.py:101` 已定义，`ensure_content_schema()` 幂等创建 |
| step_checker 致命缺陷（`|` 未转义、`\2` 分组错误） | ✅ 已修复 | 现统一复用 `apex_math.parser` + `apex_math.equivalence` |

以下为我独立审查发现的 **全新问题**。

---

## 一、致命问题（Critical）— 必须立即修复

### 1.1 CSP 安全头配置存在 XSS 放大面

**严重级别**: 🔴 Critical  
**影响文件**: `apex-web/apex_web/api/server.py` 第 ~180 行

```python
response.headers["Content-Security-Policy"] = (
    "default-src 'self'; "
    "script-src 'self' 'unsafe-inline';  # ← 危险！
    "style-src 'self' 'unsafe-inline';   # ← 危险！
    ...
)
```

**问题**:
- `'unsafe-inline'` 在 `script-src` 中意味着任何注入的 `<script>` 标签都能执行——相当于 CSP 保护完全失效
- 虽然 SPA 是单文件内联脚本，但 CSP 的设计目标是"即使有人突破其他防线也无法执行恶意 JS"
- 前端 `index.html` 中有大量 `onclick="..."` 内联事件处理器，这也会绕过 CSP（如果没有 nonce）

**修复方案**: 使用 nonce 机制：

```python
_nonce = secrets.token_hex(16)
response.headers["Content-Security-Policy"] = (
    "default-src 'self'; "
    f"script-src 'self' 'nonce-{_nonce}'; "
    f"style-src 'self' 'nonce-{_nonce}'; "
    ...
)
# 同时在 index.html 的 <script nonce="..."> 中注入
```

**替代方案（更快）**: 由于 SPA 是单文件内联，可以改用 `Content-Security-Policy-Report-Only` 先观察，同时逐步剥离内联脚本。

---

### 1.2 CSRF 保护依赖 `apex_csrf` cookie（httponly=False）

**严重级别**: 🔴 Critical  
**影响文件**: `apex-web/apex_web/api/middleware.py` 第 ~80 行

```python
response.set_cookie(
    "apex_csrf", secrets.token_hex(16),
    samesite="lax", httponly=False,  # ← 非 HttpOnly
    ...
)
```

**问题**:
- `httponly=False` 意味着 XSS 攻击者可以通过 `document.cookie` 读取 CSRF token
- 如果 CSP 的 `'unsafe-inline'` 被利用（见 1.1），攻击者可以窃取 token 并发起任意 POST 请求
- 这是一个连锁安全问题：CSP 失效 + CSRF 可窃取 = 完全无保护

**修复方案**:
```python
# 方案 A：改为 HttpOnly + 前端手动携带
response.set_cookie("apex_csrf", ..., httponly=True, ...)
# 前端 api() 函数中读取 cookie（fetch 不会自动发送 HttpOnly cookie，
# 但可通过 document.cookie 读取——等等，HttpOnly 不能读取！）

# 方案 B（推荐）：使用 SameSite=Strict + 移除 csrf 检查
# 现代浏览器 SameSite=Strict 已足够防御 CSRF，无需 cookie 检查
```

实际上，`SameSite=Lax` + `Secure`（HTTPS 下）+ 正确的 CSP nonce 已经提供了足够的 CSRF 保护。当前 `httponly=False` 的设计是为了让前端能读取 cookie 回填到 header——这是双重提交模式的变种，但比纯 cookie 方案脆弱。

---

### 1.3 解答题批改的 AI prompt 注入风险

**严重级别**: 🟠 High  
**影响文件**: `apex-web/apex_web/core/practice.py` 第 ~620 行

```python
prompt = f"""题目：{question.content}
标准答案：{standard}
...
学生解答过程：
{user[:2500]}
..."""
```

**问题**:
- 学生答案被直接拼接到 prompt 中，虽然截断了 2500 字符，但仍然可能被注入恶意指令
- 虽然 cockpit 有 `_INJECTION_PATTERNS` 检测，但 **判题场景刻意禁用了注入检测**（见 cockpit.py 注释："判题场景不拦"）
- 这是有意的——因为学生答案可能是数学表达式，误杀会导致判题失败
- 但攻击者可以构造恶意答案绕过检测

**修复方案**: 在 prompt 中使用 XML 标签分隔学生输入：
```python
prompt = f"""题目：{question.content}
...
学生解答过程：
<student_answer>{sanitize(user[:2500])}</student_answer>
..."""
```

---

## 二、高风险问题（High）

### 2.1 API 成本追踪的定价模型不准确

**严重级别**: 🟠 High  
**影响文件**: `apex-web/apex_web/core/cockpit.py` 第 ~345 行

```python
_API_PRICES_PER_M: dict[str, tuple[float, float]] = {
    "zhipu": (0.0, 0.0),         # GLM-4.7-Flash 永久免费 ✅
    "deepseek": (1.0, 2.0),      # V4-Flash 极低价 ⚠️
    "dashscope": (0.03, 0.06),   # Qwen3.7-Flash 超低价 ⚠️
    "siliconflow": (2.0, 4.0),
}
```

**问题**:
- DeepSeek V4-Flash 的实际价格可能已变化（2026-07 的定价可能已过时）
- SiliconFlow 是聚合平台，不同供应商价格差异巨大，固定 2.0/4.0 元/M 不准确
- 如果预算管控基于不准确的价格，可能导致意外超支或预算虚高

**修复方案**:
- 从 API 提供商获取实时定价（如果有 API 的话）
- 或者至少添加注释说明定价日期，并设置定期更新提醒
- 在 UI 中标注"定价仅供参考"

---

### 2.2 并发控制的全局单例可能导致多租户下的竞态

**严重级别**: 🟠 High  
**影响文件**: `apex-web/apex_web/core/cockpit.py` 第 ~460 行

```python
_instance: AIRouter | None = None

def get_airouter() -> AIRouter:
    global _instance
    if _instance is None:
        _instance = AIRouter()
    return _instance
```

**问题**:
- `AIRouter` 是进程内单例，包含 `ResponseCache`、`ConcurrencyGuard`、`LoadMonitor`
- 在 uwsgi/gunicorn 多 worker 模式下，每个 worker 有独立的单例——这没问题
- 但在单个 uvicorn 进程中，所有用户的 AI 请求共享同一个 `ConcurrencyGuard`
- `_API_CONCURRENT_LIMIT = 3` 对多用户场景太低：3 个并发意味着如果 5 个学生同时问问题，2 个会被排队

**修复方案**:
- 考虑将并发限制改为 per-user 或 per-session
- 或者提高默认并发上限（免费 API 通常允许更高并发）
- 在设置页暴露 `api_concurrency` 给管理员调整

---

### 2.3 练习模式自适应难度窗口过小

**严重级别**: 🟠 High  
**影响文件**: `apex-web/apex_web/core/practice.py` 第 ~430 行

```python
if recent_acc >= 0.8:
    window_low, window_high = 0.10, 0.25
elif recent_acc <= 0.4:
    window_low, window_high = 0.08, 0.08
else:
    window_low, window_high = 0.15, 0.15
```

**问题**:
- 难度窗口是基于 `difficulty` 0.0-1.0 的绝对偏差，不是相对百分比
- 0.15 的窗口意味着如果推荐难度是 0.5，实际范围是 [0.35, 0.65]
- 对于初学者（θ 值低），0.35 可能太难；对于高手（θ 值高），0.65 可能太简单
- 窗口没有考虑 IRT θ 值的实际分布

**修复方案**:
- 结合 `AdaptiveEngine.recommended_difficulty()` 的输出动态调整窗口
- 使用 IRT θ 值映射到难度范围，而非固定偏差

---

### 2.4 后台配图生成可能阻塞启动

**严重级别**: 🟠 High  
**影响文件**: `apex-web/apex_web/api/server.py` 第 ~50 行

```python
threading.Thread(target=_auto_generate_all_missing_figures, ...).start()
```

**问题**:
- 这个线程在后台运行，但 `timeout=120s` 的 API 调用可能在循环中累积
- 如果题库有 100+ 道"如图"题且 API 并发限制为 3，可能需要数小时才能完成
- 期间持续消耗 API 配额，可能影响正常用户请求

**修复方案**:
- 添加每日最大配图数量限制（如每天最多 50 张）
- 或者改为 cron 任务/定时任务，而非启动时一次性生成
- 在设置页暴露"自动配图"开关

---

### 2.5 考试交卷时未调用 AI 批改解答题

**严重级别**: 🟠 Medium  
**影响文件**: `apex-web/apex_web/api/exam.py` 第 ~230 行

```python
fb = check_answer(db, qid, user_ans, enrich_with_ai=False)
```

**问题**:
- 模拟考试中如果包含解答题（`question_type="solution"`），`check_answer` 返回 `need_ai_grading=True`
- 但交卷接口没有处理这种情况——解答题会被标记为"未作答"或直接跳过
- 学生交卷后看不到解答题的分数

**修复方案**:
- 在交卷时检测解答题，异步调用 `grade_solution`
- 或者在交卷结果中明确列出"待 AI 批改"的题目

---

## 三、中风险问题（Medium）

### 3.1 前端 JS 中大量内联事件处理器

**严重级别**: 🟡 Medium  
**影响文件**: `apex-web/apex_web/static/index.html` 第 ~420 行

```html
<a class="nav-link" onclick="nav('dashboard')">今日学习</a>
<button onclick="doLogout()">⎋</button>
<button onclick="saveSettings()">保存</button>
```

**问题**:
- 与 CSP 的 `'unsafe-inline'` 配合，使得 XSS 攻击面增大
- 内联 `onclick` 无法被 CSP nonce 保护（nonce 只作用于 `<script>` 标签）

**修复方案**: 逐步迁移到事件委托：
```javascript
document.addEventListener('click', (e) => {
  const target = e.target.closest('[data-nav]');
  if (target) nav(target.dataset.nav);
});
```

---

### 3.2 主题切换在亮色模式下配图反色可能误判

**严重级别**: 🟡 Medium  
**影响文件**: `apex-web/apex_web/static/js/app.js` 第 ~600 行

```javascript
// 深色成图（烤死深底）或透明底浅色线 → 亮色主题下反色
if ((coverage > 0.9 && L < 0.42) || (coverage < 0.6 && L > 0.55)) {
  img.classList.add('fig-dark-styled');
}
```

**问题**:
- 8×8 采样的置信度较低，可能误判浅色背景的题目图片
- 特别是扫描件（白底黑字）可能被错误反色

**修复方案**: 提高采样分辨率（至少 32×32），或增加透明度检测

---

### 3.3 知识图谱 D3 加载失败无用户提示

**严重级别**: 🟡 Medium  
**影响文件**: `apex-web/apex_web/static/index.html` 第 ~520 行

```javascript
if (idx >= mirrors.length) {
  console.error('D3 全部镜像加载失败');
  window._d3Queue.forEach(fn => fn(new Error('D3 加载失败')));
  ...
}
```

**问题**:
- D3 加载失败只在 console 报错，用户看到空白图谱页面
- 没有用户可见的错误提示

**修复方案**: 在图谱页面显示"图形库加载失败，请检查网络"的提示

---

### 3.4 教师工作台作业布置缺少实际 API 对接

**严重级别**: 🟡 Medium  
**影响文件**: `apex-web/apex_web/static/js/pages/teacher_workspace.js`

**问题**:
- 前端渲染了完整的"作业布置"面板（筛选条件、知识点多选、难度范围等）
- 但 `generateHomework()` 等函数调用的是不存在的 API 端点
- 这是一个已渲染但未实现的功能

**修复方案**: 要么实现完整的作业布置 API，要么隐藏未完成的功能

---

## 四、低风险问题（Low）

### 4.1 `_global_cache` 线程安全问题

**影响文件**: `apex-db/apex_db/database.py`

`_ThreadDB` 的 `read_conn` 属性在读写切换时可能有短暂窗口读到 `None`。

### 4.2 FSRS 权重缓存无过期机制

**影响文件**: `apex-fsrs/apex_fsrs/scheduler.py`

修改 `request_retention` 或 `max_interval` 后，已缓存的 FSRS 实例不会更新。

### 4.3 日志中可能泄露敏感信息

**影响文件**: `apex-web/apex_web/api/middleware.py`

请求日志包含 IP 地址，如果 API 端点路径包含用户敏感数据（如 `/api/practice/answer`），日志可能成为攻击者的信息源。

### 4.4 数学表达式解析器 `e` 符号歧义

**影响文件**: `apex-math/apex_math/parser.py`

`e` 被定义为普通符号而非 `sp.E`（欧拉数），导致 `e^x` 无法正确解析。

---

## 五、功能完整性审查

### 5.1 已完成的功能 ✅

| 功能 | 状态 | 备注 |
|------|------|------|
| 练习（四种题型） | ✅ 完整 | 填空/选择/解答/变式 |
| 考试（模拟+真题） | ✅ 完整 | 新高考 19 题结构 |
| 错题本 | ✅ 完整 | FSRS 重排程 + AI 讲错因 |
| 复习（Anki 模式） | ✅ 完整 | 先回忆再看答案 |
| 知识图谱 | ✅ 完整 | PyVis + D3 双渲染 |
| 学习报告 | ✅ 完整 | 周/月复盘 + 分数预测 |
| 成就系统 | ✅ 完整 | 35 个成就 |
| AI 训练舱 | ✅ 完整 | 流式/同步双模式 |
| 解答题 AI 批改 | ✅ 完整 | 分步给分 + 错误类型 |
| 教师工作台 | ⚠️ 部分 | 前端已渲染，API 未实现 |
| 家长周报 | ✅ 完整 | 品牌抬头 + 自动小结 |
| 机构白标 | ✅ 完整 | 全局换肤 |
| 邀请码注册 | ✅ 完整 | 防注册滥用 |
| 文档导入 | ✅ 完整 | PDF/DOCX 解析 |
| 拍照录题 | ✅ 完整 | Vision API OCR |
| 速练三模块 | ✅ 完整 | 限时连刷 |
| 自适应难度 | ✅ 完整 | IRT + BKT 联动 |
| 分步解析 | ✅ 完整 | AI 生成 + 缓存 |
| 反例生成 | ✅ 完整 | 错因分析 |
| CMO 思维导图 | ✅ 完整 | 高阶解题策略 |

### 5.2 缺失/不完整的功能 ⚠️

| 功能 | 状态 | 说明 |
|------|------|------|
| 教师实时课堂模式 | ❌ 未实现 | 前端有入口，无后端支持 |
| 作业布置 API | ❌ 未实现 | 前端已渲染面板 |
| 学情预警推送 | ❌ 未实现 | BKT 掌握度 < 0.3 标记 |
| 微信分享家长周报 | ❌ 未实现 | 仅有 PDF 导出 |
| 考试解答题 AI 批改 | ⚠️ 部分 | 交卷时未调用 |
| 多语言支持 | ❌ 未实现 | 仅中文 |

---

## 六、API 替代方案评估：Agnes AIGC vs GLM

用户提到"API 不用 GLM，用 Agnes 的怎么样"。以下是详细评估：

### 6.1 当前 API 架构现状

```
AIRouter (cockpit.py)
├── 三槽位路由: strong / fast / vision
├── 供应商预设: zhipu(deepseek/dashscope/siliconflow/custom)
├── 本地兜底: Ollama (qwen2.5-math:7b / deepseek-r1:8b / gemma2:9b)
└── 降级链: API → Ollama → SymPy
```

### 6.2 Agnes AIGC API 能力分析

| 能力 | Agnes AIGC | 当前 GLM API | 适用场景 |
|------|-----------|-------------|---------|
| 文生图 | ✅ | ❌ | 题目配图生成 |
| 图生图 | ✅ | ❌ | 题目配图编辑/风格化 |
| 文生视频 | ✅ | ❌ | 教学动画（未来扩展） |
| 图生视频 | ✅ | ❌ | 题目动态演示 |
| 文本对话 | ✅ | ✅ | AI 训练舱/批改 |
| 视觉理解 | ✅ | ✅ | 拍照录题 OCR |
| 成本 | 按量计费 | GLM-4.7-Flash 免费 | 成本对比 |

### 6.3 集成 Agnes AIGC 的可行性

**优势**:
1. **图文一体**: Agnes 同时支持文本和图像生成，可以替代 `apex-graphics` 的自动配图管线
2. **图生视频**: 未来可以做"题目动态演示"——将静态几何题变成动画
3. **质量更高**: Agnes 的图像生成质量远超 matplotlib 自动绘图

**劣势**:
1. **成本**: Agnes 按量计费，GLM-4.7-Flash 免费
2. **依赖外部服务**: 离线场景无法使用
3. **集成工作量**: 需要改造 `AIRouter` 添加 Agnes provider

**改造方案**:

```python
# cockpit.py 中添加 Agnes 供应商
_API_PRESET_MODELS = {
    ...
    "agnes": {
        "strong": "agnes-text-v1",      # 文本对话/批改
        "fast": "agnes-text-v1",        # 错因讲解/导入增强
        "vision": "agnes-image-v2",     # 视觉理解/OCR
    },
}

# 新增 _complete_agnes 方法
def _complete_agnes(self, model: str, prompt: str, ...) -> tuple[str, str]:
    """调用 Agnes AIGC API（OpenAI 兼容格式）。"""
    # 复用现有的 httpx.post 逻辑，只需更换 base_url 和 key
    ...
```

### 6.4 推荐方案

**短期（1-2 周）**: 保持现有 GLM API + Ollama 兜底，修复上述安全问题

**中期（1-2 月）**: 
1. 添加 Agnes AIGC 作为可选 provider
2. 用 Agnes 图生图 替代 `apex-graphics` 的自动配图
3. 保留 GLM 作为文本主力（免费）

**长期（3-6 月）**:
1. 评估 Agnes 文本模型质量，决定是否迁移
2. 用 Agnes 图生视频 做"题目动态演示"特色功能
3. 混合架构：文本走 GLM（免费），图像/视频走 Agnes

---

## 七、修复优先级建议

| 优先级 | 问题 | 预计工作量 | 风险 |
|--------|------|-----------|------|
| **P0** | 修复 CSP 安全头（移除 unsafe-inline） | 2小时 | 🔴 XSS |
| **P0** | 修复 CSRF cookie（httponly=False） | 1小时 | 🔴 CSRF |
| **P1** | 解答题交卷时调用 AI 批改 | 30分钟 | 🟠 功能缺失 |
| **P1** | 后台配图生成限速 | 30分钟 | 🟠 API 配额耗尽 |
| **P2** | 教师工作台 API 对接 | 4小时 | 🟡 功能不完整 |
| **P2** | 知识图谱 D3 加载失败提示 | 15分钟 | 🟡 用户体验 |
| **P2** | API 成本定价更新 | 30分钟 | 🟡 预算不准 |
| **P3** | 集成 Agnes AIGC 作为可选 provider | 8小时 | 🟢 功能扩展 |
| **P3** | 自适应难度窗口优化 | 2小时 | 🟢 体验优化 |
| **P3** | FSRS 权重缓存过期 | 1小时 | 🟢 维护性 |

---

## 八、总体评价

### 优点
1. **模块化设计优秀**: 21 个独立包，职责清晰，uv workspace monorepo
2. **数学引擎扎实**: SymPy 精确判题 + 多维等价校验 + 逐行推导
3. **AI 路由成熟**: 三槽位 + 缓存 + 并发控制 + 429 熔断 + 成本追踪
4. **前端质量高**: 单文件 SPA 设计精致，KaTeX 公式渲染完善，Lightbox 交互流畅
5. **安全加固到位**: bcrypt 密码 + CSRF + 限流 + 防爆破 + 邀请码注册
6. **教育心理学设计**: 暗色主题护眼、低饱和反馈色、无装饰性动效

### 待改进
1. **CSP 安全头**: `'unsafe-inline'` 使 CSP 保护基本失效
2. **CSRF 保护**: `httponly=False` 的 cookie 可被 XSS 窃取
3. **教师工作台**: 前端已渲染但 API 未实现
4. **考试解答题**: 交卷时未调用 AI 批改
5. **配图生成**: 后台启动时批量生成可能耗尽 API 配额
6. **Agnes AIGC**: 未集成，错失图文一体的扩展机会

### 综合评分
- **代码质量**: 8.5/10
- **安全性**: 6.5/10（CSP/CSRF 问题拉低）
- **数学准确性**: 9/10
- **功能完整性**: 8/10（教师工作台未完成）
- **可扩展性**: 8/10

### 一句话总结
**核心产品已非常成熟，安全头配置是唯一的紧急修复项。Agnes AIGC 可作为中长期扩展方向，短期内保持 GLM + Ollama 双引擎即可。**
