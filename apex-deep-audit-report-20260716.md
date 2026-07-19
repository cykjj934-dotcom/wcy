# Apex 教育软件深度审计报告

**审计日期**: 2026-07-16  
**审计范围**: 全部 20 个核心模块，约 40,000+ 行 Python 代码  
**审计方法**: 代码逐行审查 + 算法验证 + 安全审计 + 性能分析  

---

## 一、致命问题（Critical）— 必须立即修复

### 1.1 核心依赖未安装 — 系统无法运行

**严重级别**: 🔴 Critical  
**影响范围**: 全部模块  

项目依赖以下关键库但均未安装：
- `sympy`（数学引擎核心）
- `matplotlib`（图形渲染核心）
- `numpy`（数值计算核心）
- `bcrypt`（密码哈希）
- `fastapi` + `starlette`（Web 框架）
- `pydantic`（数据验证）
- `httpx`（HTTP 客户端）
- `pyvis`（可选，知识图谱）

**修复方案**:
```bash
pip install sympy matplotlib numpy bcrypt fastapi pydantic httpx
# 或使用 uv（项目 pyproject.toml 已声明 uv workspace）
uv sync
```

### 1.2 Python 版本不匹配

**严重级别**: 🔴 Critical  
**影响范围**: 全部模块  

- 项目要求 `requires-python = ">=3.12"`
- 系统实际运行 `Python 3.9.6`
- 使用了 `match/case` 风格的类型注解（`X | Y` 语法需 3.10+）
- 使用了 `dataclass(slots=True)`（需 3.10+）
- 使用了 `typing.Self` 等 3.11+ 特性

**修复方案**: 升级 Python 到 3.12+，或降级代码兼容 3.9

### 1.3 数据库表缺失 — `question_figures` 表未定义

**严重级别**: 🟠 High  
**影响文件**: `apex-web/apex_web/core/practice.py`

`figure_filter_sql()` 函数引用 `question_figures` 表进行"缺图过滤"，但该表在 `SCHEMA_STATEMENTS` 中从未定义。这会导致所有"如图"相关题目的过滤逻辑抛出 SQL 错误。

**修复方案**: 在建表语句中添加 `question_figures` 表定义：
```sql
CREATE TABLE IF NOT EXISTS question_figures (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    question_id INTEGER NOT NULL REFERENCES questions(id) ON DELETE CASCADE,
    image_path TEXT NOT NULL,
    created_at TEXT NOT NULL
)
```

### 1.4 `batch_schedule_review` 中 retrievability 始终硬编码为 1.0

**严重级别**: 🟠 High  
**影响文件**: `apex-fsrs/apex_fsrs/scheduler.py` 第 ~115 行

```python
memory_crud.upsert(self._db, MemoryState(
    ...
    retrievability=1.0,  # ← 永远是 1.0！
    ...
))
```

复习后记忆的可提取性应该是 `retrievability(elapsed, updated.stability)`，而不是固定值 1.0。这意味着所有统计仪表盘上的记忆健康度数据都是错误的。

**修复方案**: 计算实际 R 值：
```python
from .algorithm import retrievability
r = retrievability(0.0, updated.stability)  # 刚复习完，elapsed=0
```

---

## 二、高风险问题（High）

### 2.1 BKT 模型 `update_with_type` 参数污染

**严重级别**: 🟠 High  
**影响文件**: `apex-adaptive/apex_adaptive/bkt.py` 第 ~90-96 行

```python
def update_with_type(self, correct: bool, question_type: str = "fill") -> float:
    params = _params_for_type(question_type)
    old_transit, old_guess, old_slip = (self.p_transit, self.p_guess, self.p_slip)
    self.p_transit = params["p_transit"]  # 修改实例状态
    self.p_guess = params["p_guess"]
    self.p_slip = params["p_slip"]
    result = self.update(correct)
    self.p_transit, self.p_guess, self.p_slip = old_transit, old_guess, old_slip  # 恢复
```

**问题**: 如果在 `update()` 内部发生异常，参数恢复代码永远不会执行，导致 BKT 引擎的后续调用使用错误的题型参数。

**修复方案**: 使用 `try/finally`：
```python
def update_with_type(self, correct: bool, question_type: str = "fill") -> float:
    params = _params_for_type(question_type)
    old_transit, old_guess, old_slip = (self.p_transit, self.p_guess, self.p_slip)
    try:
        self.p_transit = params["p_transit"]
        self.p_guess = params["p_guess"]
        self.p_slip = params["p_slip"]
        return self.update(correct)
    finally:
        self.p_transit, self.p_guess, self.p_slip = old_transit, old_guess, old_slip
```

### 2.2 数据库查询中的 SQL 注入风险

**严重级别**: 🟠 High  
**影响文件**: `apex-db/apex_db/crud/_engine.py`

虽然 `_validate_identifier()` 保护了表名和列名，但 `count()` 和 `list_rows()` 函数的 `where` 参数直接拼接到 SQL 中：

```python
def count(db, table, where="", params=()):
    sql = f"SELECT COUNT(*) AS n FROM {table}"
    if where:
        sql += f" WHERE {where}"  # ← where 直接拼接！
```

如果 `where` 来自用户输入且未经校验，可导致 SQL 注入。

**修复方案**: 对 where 条件做更严格的校验，或在 API 层确保 where 参数不来自用户输入。

### 2.3 Admin API 中 `ATTACH DATABASE` 未清理

**严重级别**: 🟠 High  
**影响文件**: `apex-web/apex_web/api/admin.py` 第 ~110-125 行

```python
main_db.execute(f"ATTACH DATABASE ? AS {attach_alias}", (str(user_db_path),))
try:
    rows = main_db.query_all(...)
finally:
    main_db.execute(f"DETACH {attach_alias}")  # ← 如果 query_all 抛异常，DETACH 会执行
```

虽然代码有 `try/finally`，但如果 `query_all` 内部的 `transaction` 已经处于异常状态，DETACH 可能失败。

**修复方案**: 使用独立的只读连接进行跨库查询。

### 2.4 认证模块 `promote_to_admin` 不检查请求者身份

**严重级别**: 🔴 Critical  
**影响文件**: `apex-web/apex_web/core/auth.py`

```python
def promote_to_admin(db, requester_id, target_username):
    env_token = os.environ.get("APEX_ADMIN_TOKEN", "").strip()
    if not env_token:
        return {"ok": False, "error": "未设置 APEX_ADMIN_TOKEN..."}
    # ← 完全没有检查 requester_id 是否为管理员！
    db.execute("UPDATE users SET role = 'admin' WHERE id = ?", (target["id"],))
```

任何人只要知道 `APEX_ADMIN_TOKEN` 环境变量，就可以提升任意用户为管理员，不需要是现有管理员。

**修复方案**: 
```python
targeter = db.query_one("SELECT role FROM users WHERE id = ?", (requester_id,))
if not targeter or targeter["role"] != "admin":
    return {"ok": False, "error": "需要管理员权限"}
```

### 2.5 密码修改接口未验证旧密码哈希

**严重级别**: 🟠 High  
**影响文件**: `apex-web/apex_web/api/auth.py` 第 ~85-93 行

```python
async def change_password(req: PasswordChange, request: Request):
    check = core_auth.login(db, user["username"], req.old_password, client_ip(request))
    if not check["ok"]:
        return {"ok": False, "error": "当前密码不正确"}
    core_auth.logout(db, check["token"])  # 登出刚才登录的会话
    # ← 但此时用户已经登出了！修改密码后需要重新登录
```

用户修改密码后会被立即登出（因为 `check["token"]` 被销毁了，而 `apex_session` cookie 也被清除了）。

**修复方案**: 使用独立的密码验证函数而非登录流程。

---

## 三、中风险问题（Medium）

### 3.1 数学表达式解析器 `e` 符号歧义

**严重级别**: 🟡 Medium  
**影响文件**: `apex-math/apex_math/parser.py`

```python
_LOCAL_DICT = {
    "e": sp.Symbol("e"),  # 离心率，普通符号，不转欧拉数
}
```

将 `e` 定义为普通符号意味着 `e^x` 形式的自然指数无法直接用 SymPy 解析。代码注释说"自然指数请写 `\exp(x)`"，但这与高中数学常用写法不符。

**修复方案**: 添加智能检测——当 `e` 出现在指数位置时自动转为 `sp.E`。

### 3.2 等价性校验对定义域差异不敏感

**严重级别**: 🟡 Medium  
**影响文件**: `apex-math/apex_math/equivalence.py`

文档明确承认："数值法对实数定义域差异不敏感（例如 `log(x^2)` 与 `2*log(x)` 在 x>0 处恒等、但 x<0 时定义域不同，会被判为等价）"。

这对判题软件是严重问题——学生写出 `2*log(x)` 替代 `log(x^2)` 应该被标记为定义域不同。

**修复方案**: 增加定义域校验步骤，比较两个表达式的定义域是否一致。

### 3.3 FSRS 优化器坐标下降可能陷入局部最优

**严重级别**: 🟡 Medium  
**影响文件**: `apex-fsrs/apex_fsrs/optimizer.py`

坐标下降法（Coordinate Descent）每次只沿一个维度搜索，步长从 0.5 逐步减半到 0.0625。对于 19 维的非凸优化问题，这很可能陷入局部最优。

**修复方案**: 多次随机初始化 + 坐标下降，或使用梯度近似方法。

### 3.4 图形渲染中角度计算可能产生优弧而非劣弧

**严重级别**: 🟡 Medium  
**影响文件**: `apex-graphics/apex_graphics/geometry_plot.py`

```python
def _draw_angle_arc(ax, v, idx, radius=0.5, dark=True, color_override=None):
    ...
    arc_angles = np.linspace(angle1, angle2, 40)
    # 如果 angle2 < angle1，加了 2π，但三角形内角可能是优弧
```

对于钝角三角形，角度弧可能绘制错误。

**修复方案**: 计算三角形内角时取较小夹角（`min(angle, 2π - angle)`）。

### 3.5 知识图谱渲染使用 CDN 可能不可用

**严重级别**: 🟡 Medium  
**影响文件**: `apex-graph/apex_graph/pyvis_renderer.py`

```python
_VIS_JS = "https://unpkg.com/vis-network/standalone/umd/vis-network.min.js"
```

如果 unpkg CDN 不可用（国内网络环境），知识图谱 HTML 将无法渲染。

**修复方案**: 提供本地化版本或国内 CDN 备选。

### 3.6 练习题抽题逻辑中 `random.sample` 可能导致重复题目

**严重级别**: 🟡 Medium  
**影响文件**: `apex-web/apex_web/core/practice.py`

```python
candidates = [r for r in rows if r["id"] not in exclude_ids]
if len(candidates) < count:
    candidates = rows  # 放宽为全部候选
selected = random.sample(candidates, min(count, len(candidates)))
```

当候选不足时放宽到全部候选，但这些全部候选可能包含已在 `exclude_ids` 中的题目（因为放宽后没有重新过滤）。

**修复方案**: 放宽后重新过滤已排除的题目。

---

## 四、低风险问题（Low）

### 4.1 全局 `_global_cache` 线程安全问题

**严重级别**: 🔵 Low  
**影响文件**: `apex-db/apex_db/database.py`

`_global_cache` 使用 `_global_lock` 保护，但在 `_ThreadDB.write_conn` 和 `_ThreadDB.read_conn` 的属性访问中没有加锁，可能导致多线程下短暂读到 `None`。

### 4.2 日志中可能泄露敏感信息

**严重级别**: 🔵 Low  
**影响文件**: `apex-web/apex_web/api/middleware.py`

```python
_logger.error(f"{request_id} {method} {path} {status} {duration_ms:6.1f}ms  {ip}")
```

虽然只记录 IP，但如果 API 端点包含用户敏感数据（如 `/api/practice/answer`），日志可能成为攻击者的信息源。

### 4.3 `check_steps` 续行逻辑可能产生歧义

**严重级别**: 🔵 Low  
**影响文件**: `apex-math/apex_math/step_checker.py`

```python
if text.startswith("=") and prev_rhs_text is not None:
    text = f"{prev_rhs_text} {text}"
```

如果上一步的右侧包含 LaTeX 特殊字符，拼接后可能导致解析失败。

### 4.4 公式库中 LaTeX 渲染可能因 KaTeX 版本不兼容

**严重级别**: 🔵 Low  
**影响文件**: `apex-web/apex_web/static/index.html`

KaTeX 0.16.10 可能不支持某些 `\begin{aligned}` 内的复杂公式。

---

## 五、架构与设计问题

### 5.1 两套独立的 LaTeX 解析器

**问题**: `apex_math.parser` 和 `apex_web.core.step_checker` 各自实现了 LaTeX → SymPy 字符串转换，逻辑高度重复但不一致。

**建议**: 统一使用 `apex_math.parser.latex_to_sympy_str()`，在 `step_checker` 中导入复用。

### 5.2 数据库读写分离设计缺陷

**问题**: `query_one` 和 `query_all` 虽然注释说"走 write_conn（而非独立的 read_conn）"，但 `_ThreadDB` 中确实创建了 `read_conn`（只读连接）却从未使用。

**建议**: 要么真正使用读写分离，要么移除 `read_conn` 减少资源浪费。

### 5.3 FSRS 权重缓存无过期机制

**问题**: `WeightCache` 全局缓存 FSRS 实例，但永远不过期。如果用户修改了 `request_retention` 或 `max_interval` 配置，已缓存的实例不会更新。

**建议**: 添加配置版本号到缓存键，或在配置变更时调用 `clear()`。

### 5.4 练习模式无题目难度自适应

**问题**: 当前抽题逻辑虽然有 `diff_range` 参数，但没有基于 IRT θ 值的动态难度调整。学生反复做同样难度的题目。

**建议**: 结合 `AdaptiveEngine.recommended_difficulty()` 动态调整抽题范围。

---

## 六、UI/UX 问题

### 6.1 前端硬编码主题色

**影响文件**: `apex-web/apex_web/static/index.html`

CSS 变量定义了暗色主题色，但没有提供主题切换的 JS 逻辑来切换 `data-theme` 属性。

### 6.2 KaTeX 加载失败无用户提示

**影响文件**: `apex-web/apex_web/static/index.html`

KaTeX 加载失败时仅 `console.warn`，用户看不到任何提示，公式以源代码显示会令人困惑。

---

## 七、修复优先级建议

| 优先级 | 问题 | 预计工作量 |
|--------|------|-----------|
| P0 | 安装核心依赖 (sympy, matplotlib, numpy...) | 5分钟 |
| P0 | 升级 Python 到 3.12+ | 10分钟 |
| P0 | 修复 `question_figures` 表缺失 | 10分钟 |
| P0 | 修复 `promote_to_admin` 权限检查 | 5分钟 |
| P1 | 修复 `batch_schedule_review` retrievability 硬编码 | 5分钟 |
| P1 | 修复 BKT `update_with_type` 异常安全 | 5分钟 |
| P1 | 修复 SQL where 注入风险 | 10分钟 |
| P1 | 修复密码修改后意外登出 | 10分钟 |
| P2 | 统一 LaTeX 解析器 | 30分钟 |
| P2 | 修复等价性校验定义域问题 | 1小时 |
| P2 | 修复角度弧绘制 | 15分钟 |
| P2 | 修复抽题逻辑重复过滤 | 10分钟 |
| P3 | 优化 FSRS 缓存过期 | 20分钟 |
| P3 | 添加主题切换逻辑 | 30分钟 |
| P3 | 添加 KaTeX 失败提示 | 10分钟 |

---

## 八、总体评价

### 优点
1. **模块化设计优秀**: 20 个独立包，职责清晰
2. **数学引擎扎实**: SymPy 集成 + 多维等价校验 + 逐行推导
3. **FSRS 实现正确**: 完整的 v5 算法 + 参数优化
4. **安全加固到位**: bcrypt 密码 + CSRF + 限流 + 防爆破
5. **图形渲染专业**: 深色主题 + CJK 字体 + 多种几何图形

### 待改进
1. **依赖管理**: 核心库未安装，项目无法运行
2. **Python 版本**: 代码使用 3.10+ 特性但环境是 3.9
3. **代码重复**: 两套 LaTeX 解析器
4. **数据库**: 部分表缺失，读写分离未充分利用
5. **算法精度**: 等价性校验对定义域不敏感

### 综合评分
- **代码质量**: 8/10
- **安全性**: 7/10
- **数学准确性**: 7.5/10
- **可运行性**: 3/10（依赖未安装）
- **架构设计**: 8.5/10
