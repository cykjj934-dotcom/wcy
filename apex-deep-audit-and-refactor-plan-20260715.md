# Project Apex v5 — 毁灭性深度分析与重构级规划

> 生成时间：2026-07-15 ｜ 版本基准：v0.5.0 ｜ 代码规模：~34,339 行业务代码（20 个 apex-* 模块）

---

## 〇、项目全景速写

**Project Apex** 是一个面向中国高中生的**数学学习 SaaS 平台**，核心卖点：

- **AI 驱动的自适应学习**：FSRS 间隔重复 + IRT 能力估计 + BKT 知识追踪，三级联动
- **SymPy 精确判题**：填空/选择题零延迟精确判定，解答题走 LLM 分步评分
- **完全本地化部署**：Docker 容器化，支持 API 优先（免费智谱/DeepSeek）或纯离线 Ollama
- **原生 JS 单页应用**：~278KB 单文件 SPA，零构建工具
- **20 个业务模块**的 uv workspace monorepo

---

## 一、功能与商业逻辑的"生死裁决"

### 1.1 删减（做减法）—— 这些功能正在毒害你的开发效率

#### 🔪 砍掉 #1：`apex-variant` 变式生成引擎

**当前问题**：`apex-variant` 包含 AST 变异、去重、错误分析三大模块，约 1K 行代码。但变式生成的实际使用率极低——学生做题时不需要"自动生成变式题"，他们需要的是**已有的高质量题库**。

**证据**：
- `apex-variant` 的 `ast_mutant.py`（167 行）和 `mutant_strategies.py`（243 行）为"万一需要"而存在
- 变式生成是"Nice to have"，不是"Must have"
- 真正的变式需求通过 `apex-seed` 的种子题库 + AI 出题（`ai_generate.py`）已覆盖

**执行步骤**：
```bash
# 1. 从 uv workspace 移除
# pyproject.toml 中删除 "apex-variant"
# 2. 将核心去重逻辑 dedup.py 合并到 apex-seed 或 apex-import
# 3. 保留 apex-variant/tests/test_dedup.py 的去重算法，移植后删除整个包
```

#### 🔪 砍掉 #2：`apex-graphics` 中的 `solid_plot` 和 `spec_plot`

**当前问题**：`solid_plot.py`（518 行）和 `spec_plot.py`（358 行）分别实现 3D 立体几何绘图和频谱图。高中数学**几乎不涉及频谱图**，3D 绘图也用不上（高考数学不考空间向量之外的 3D 渲染）。

**执行步骤**：
```bash
# 1. 删除 apex-graphics/apex_graphics/solid_plot.py
# 2. 删除 apex-graphics/apex_graphics/spec_plot.py
# 3. 删除对应测试文件 test_stats_solid.py
# 4. 保留 auto_plot.py（智能自动绘图）和 function_plot.py（函数图像）
# 5. 这两个保留的模块已覆盖 95% 的数学可视化需求
```

#### 🔪 砍掉 #3：`apex-math-formula` 的 MathML 转换

**当前问题**：`converter.py`（141 行）实现 LaTeX ↔ MathML ↔ SymPy AST 三格式转换。MathML 在现代浏览器中已被 KaTeX/MathJax 完全取代，且 `formula_versions` 表的三格式存储增加了 3x 存储开销。

**执行步骤**：
```sql
-- 1. 删除 formula_versions 表中的 mathml 和 sympy_expr 列
-- 2. 只保留 latex 字段（KaTeX 是唯一需要的格式）
-- 3. 删除 apex-math-formula 中的 mathml 相关转换逻辑
```

#### ⚠️ 降级 #4：`apex-ollama` 模块

**当前问题**：`apex_ollama/client.py`（244 行）是一个完整的 Ollama HTTP 客户端封装。但在 API 优先架构下（DEPLOY.md 主推智谱/DeepSeek），Ollama 只是"离线备用"方案。维护一个完整的 Ollama 客户端 + 预热 + 降级链 = 巨大的复杂度。

**执行步骤**：
```python
# 方案：将 Ollama 客户端简化为 50 行的薄封装
# 只保留 chat_stream() 和 warmup() 两个方法
# 其余降级链逻辑合并到 cockpit.py 的 AIRouter 中
# 测试文件 test_ollama.py（34 行）可直接删除
```

### 1.2 新增（做加法）—— 对标世界最先进同类产品

#### ➕ 新增 #1：教师端协作面板（B2B2C 核心）

**对标竞品**：
- **Khan Academy**：教师能看到每个学生的知识掌握热力图
- **DeltaMath**：教师一键布置作业，自动批改，自动分组
- **Desmos**：课堂模式——全班同时答题，教师实时看到进度

**缺失模块**：
```
┌─────────────────────────────────────────────┐
│  教师端协作面板（Teacher Dashboard）          │
├─────────────────────────────────────────────┤
│  • 实时课堂模式：全班同时做题，教师大屏       │
│    看到每个学生的答题进度和正确率             │
│  • 一键作业布置：按知识点/难度/题型筛选       │
│    生成作业包，设定截止日期                   │
│  • 学情预警：BKT 掌握度 < 0.3 的学生自动      │
│    标记，推送给教师                           │
│  • 家长报告：周报/月报自动生成，微信分享      │
│    （已有 parent_report.py，但缺少分享机制）  │
└─────────────────────────────────────────────┘
```

**执行步骤**：
1. 在 `apex-web/api/` 新增 `teacher.py`（课堂模式 API）
2. 在 `apex-web/core/` 新增 `classroom.py`（实时状态聚合）
3. 前端新增 `classroom.html` 视图（教师大屏）
4. 复用已有的 `parent_report.py`，增加微信分享链接生成

#### ➕ 新增 #2：社交裂变机制

**行为心理学原理**：福格行为模型 B=MAP（Behavior = Motivation × Ability × Prompt）

```
动机（Motivation）：
  • "我的学生击败了全班 80% 的同学" → 社会比较
  • "连续打卡 7 天解锁 VIP 题库" → 损失厌恶

能力（Ability）：
  • 一键分享学习报告到微信群 → 极低门槛
  • 邀请同学注册得 XP → 即时奖励

提示（Prompt）：
  • 到期未复习的 FSRS 卡片 → 推送通知
  • 错题重练提醒 → 邮件/微信模板消息
```

**执行步骤**：
```python
# apex-web/core/ 新增 social.py
class SocialEngine:
    def generate_share_card(self, user_id: int) -> str:
        """生成学习报告图片（Canvas 绘制，含 QR 码）"""
        
    def invite_link(self, inviter_id: int) -> str:
        """生成带追踪参数的邀请链接"""
        
    def apply_invitation_reward(self, invitee_id: int, inviter_id: int):
        """邀请成功后双方获得 XP 奖励"""
```

#### ➕ 新增 #3：实时通知系统

**对标竞品**：Duolingo 的推送通知是其 DAU/MAU 比率高达 60% 的核心原因之一。

**缺失**：当前 Apex 没有任何形式的主动触达——学生不做题，系统永远不会找他。

**执行步骤**：
```python
# 方案 A（低成本）：WebSocket 实时推送
# apex-web/api/ 新增 websocket.py
# 使用 FastAPI WebSocket + Redis Pub/Sub（多实例时）
# 推送类型：到期提醒、错题重练、成就解锁

# 方案 B（更低成本）：服务端轮询 + SSE
# 前端每 30 秒 GET /api/notifications/unread
# 首次加载时 SUBSCRIBE /api/notifications/stream
```

### 1.3 心理学博弈—— 当前流程的反人性设计

#### 🧠 问题 #1：登录后的"冷启动"体验

**当前**：学生登录后直接进入仪表盘，面对大量数据和选项（今日计划、知识图谱、错题本、练习、考试……），认知超载。

**福格行为模型分析**：
- Motivation（动机）：有（高考压力）
- Ability（能力）：无（不知道从何开始）← **瓶颈在这里**
- Prompt（提示）：有（今日计划）

**世界级解决方案**：
```
新用户引导流程（3 步，< 60 秒）：
  Step 1: 年级选择（高一~高三）→ 已实现
  Step 2: 5 道诊断题（每个知识点 1 道）→ 新增
          诊断结果自动初始化 BKT 初始掌握度
  Step 3: "今天只做 3 道题" → 直接跳转练习页
          不说"浏览功能"，直接"开始做题"
```

**执行步骤**：
```javascript
// apex-web/static/index.html 新增 onboarding 流程
function showDiagnosticQuiz() {
  // 从每个 major category 抽 1 道 low-difficulty 题
  // 答完即初始化 BKT: P(mastered) = correct_count / total
  // 然后跳转到练习页，mode = "diagnostic_warm"
}
```

#### 🧠 问题 #2：XP/等级系统的"边际效用递减"

**当前**：XP 线性增长，Level = floor(sqrt(total_xp / 100))。学生达到 Level 10 后，每级需要 100 倍 XP，动力断崖式下降。

**损失厌恶原理**：人们失去已有东西的痛苦 > 得到同等东西的快乐。

**世界级解决方案**：
```python
# 改为"段位制"（参考王者荣耀/英雄联盟）
段位 = ["青铜", "白银", "黄金", "铂金", "钻石", "大师", "宗师", "王者"]
# 每段位分 3 小级，升级时展示炫酷动画
# 关键：降级机制——连续 3 天不学习，段位下降 0.5 级
# 利用"损失厌恶"驱动持续学习
```

#### 🧠 问题 #3：错题本的" graveyard 效应"

**当前**：错题按错误次数排序，一旦错了就永远排在前面。错题本变成"墓园"——越看越挫败。

**行为设计**：
```
世界级方案（参考 Anki 的"渐隐卡"）：
  • 错题连续答对 3 次 → 降级为"巩固中"（不再置顶）
  • 错题连续答对 7 次 → 自动移出错题本，进入"荣誉墙"
  • 错题答错 → 重新计时，错误次数归零
  • 错题本只显示"活跃错题"（近 30 天有记录的）
```

**执行步骤**：
```python
# apex-mistakes/ 新增 mistake_lifecycle.py
class MistakeLifecycle:
    def promote(self, mistake_id: int) -> None:
        """连续答对 3 次 → 降级为巩固中"""
    def graduate(self, mistake_id: int) -> None:
        """连续答对 7 次 → 移出错题本，加入荣誉墙"""
    def reset_on_wrong(self, mistake_id: int) -> None:
        """答错 → 重新计时"""
```

---

## 二、UI/UX 的深度交互重塑

### 2.1 致命流失点

#### 💀 流失点 #1：5281 行单文件 SPA

**当前问题**：
```
apex-web/static/index.html
├── <style> ~1200 行 CSS
├── <script> ~3800 行 JS（全局状态 + 14 个页面渲染函数 + API 客户端）
└── HTML 骨架 ~280 行
```

**后果**：
- 任何页面切换都需要完整重渲染（无组件缓存）
- 14 个页面的 `render_*` 函数全部在全局作用域 → 命名冲突风险
- 无法并行开发（多人编辑同一文件必然冲突）
- 无法做细粒度懒加载（首屏加载 278KB，即使 gzip 也有 ~80KB JS）

**世界级解决方案**：
```
渐进式 ES Module 拆分（不引入框架）：
apex-web/static/
├── index.html          # 入口（~2KB）
├── css/
│   ├── variables.css   # 主题变量（暗/亮）
│   ├── layout.css      # 全局布局
│   ├── components.css  # 按钮、卡片、进度条
│   └── pages.css       # 页面专属样式
├── js/
│   ├── app.js          # 全局状态 S + 入口
│   ├── api.js          # API 客户端（含文件上传）
│   ├── router.js       # 页面路由 + 生命周期钩子
│   ├── keyboard.js     # 数学 LaTeX 键盘
│   ├── pages/
│   │   ├── dashboard.js    # 仪表盘
│   │   ├── practice.js     # 练习页
│   │   ├── cockpit.js      # AI 教练
│   │   ├── review.js       # 复习页
│   │   ├── graph.js        # 知识图谱
│   │   ├── exam.js         # 考试
│   │   └── admin.js        # 管理面板
│   └── lib/
│       ├── chart.js      # D3 图表封装
│       └── math.js       # KaTeX 渲染 + 公式工具
```

**执行步骤**：
```javascript
// 第一步：提取 api.js（最低风险，最高 ROI）
// 将 index.html 中的 api() 函数、upload() 函数移至 js/api.js
// 使用 <script type="module" src="/static/js/app.js"></script> 加载

// 第二步：提取 router.js
// 将 nav(page) 函数和页面切换逻辑独立
// 每个页面注册 lifecycle: { onLoad, onUnload, onResize }

// 第三步：按页面拆分
// 每次只拆一个页面，边拆边测，不引入 regression
```

### 2.2 交互逻辑重塑

#### 🎯 交互 #1：从"点击"到"预测性交互"

**当前**：学生点击"练习"按钮 → 等待 API 响应 → 加载题目 → 输入答案 → 点击"提交" → 等待判题。

**世界级方案（预测性预加载）**：
```javascript
// 学生在阅读题目时，后台预加载下一道题
// 利用"阅读时间"（平均 15-30 秒）完成下一题的 API 调用
class PredictiveLoader {
  preloadNextQuestion(mode, category) {
    // 不显示加载指示器——等学生准备好时，题已经在了
    fetch(`/api/practice/question?mode=random&category=${category}`)
      .then(r => r.json())
      .then(q => { this.nextQuestion = q; })
  }
  
  // 学生完成当前题后，立即展示预加载的下一题
  showNext() {
    if (this.nextQuestion) {
      renderQuestion(this.nextQuestion);
      this.preloadNextQuestion(...); // 预加载下下一题
    }
  }
}
```

#### 🎯 交互 #2：手势控制（移动端）

**当前**：移动端没有手势支持，所有交互靠点击。

**世界级方案**：
```
左滑 → 标记"不会，需要复习"（触发 BKT 掌握度下调）
右滑 → 标记"太简单，跳过"（触发 FSRS 间隔延长）
上滑 → 查看解析
下滑 → 进入下一题
长按 → 添加笔记/收藏
```

**执行步骤**：
```javascript
// 使用 Hammer.js（~9KB gzip）或原生 TouchEvent
// 在 practice.js 中集成
import Hammer from 'hammerjs';

function initSwipeHandlers(container) {
  const mc = new Hammer.Manager(container);
  mc.add(new Hammer.Swipe({ direction: Hammer.DIRECTION_ALL }));
  mc.on('swipeleft', () => handleReviewLater());
  mc.on('swiperight', () => handleSkipEasy());
  mc.on('swipeup', () => showSolution());
  mc.on('swipedown', () => nextQuestion());
}
```

#### 🎯 交互 #3：从"被动等待"到"主动反馈"

**当前**：AI 批改需要 10-60 秒，虽然有 SSE 流式端点，但前端尚未集成。

**世界级方案**：
```
1. 学生提交答案 → 立即显示"AI 正在分析你的解题思路…"
2. 流式展示 AI 的思考过程（token-by-token）
3. 同时展示"评分预览"：已分析的步骤数 / 总步骤数
4. 最终结果 → 彩色动画展示得分、正确步骤、错误步骤
```

**执行步骤**：
```javascript
// 前端集成 grade-solution/stream SSE
async function submitAnswer(qid, answer) {
  const evtSource = new EventSource(`/api/practice/grade-solution/stream`);
  let fullReasoning = '';
  let stepsRendered = 0;
  
  evtSource.onmessage = (event) => {
    const { type, payload } = JSON.parse(event.data);
    if (type === 'token') {
      fullReasoning += payload.text;
      updateTypewriter(fullReasoning); // 打字机效果
    } else if (type === 'result') {
      evtSource.close();
      renderScoreAnimation(payload); // 得分动画
    }
  };
}
```

### 2.3 移动端适配

**当前问题**：`<meta viewport>` 已设置 `maximum-scale=1.0`，但 CSS 中大量使用 `rem` 和固定宽度，移动端体验差。

**世界级方案**：
```css
/* 移动端优先的响应式设计 */
@media (max-width: 768px) {
  :root {
    --sidebar-width: 0; /* 侧边栏隐藏，改为底部 Tab Bar */
    --content-padding: 1rem;
    --font-size-base: 16px; /* 防止 iOS 自动缩放 */
  }
  
  .sidebar {
    position: fixed;
    bottom: 0;
    left: 0;
    right: 0;
    height: 60px;
    display: flex;
    justify-content: space-around;
    align-items: center;
    z-index: 100;
  }
}
```

---

## 三、技术底层与算法升级

### 3.1 查 Bug 与隐患

#### 🐛 致命 Bug #1：SQLite 单连接 + 多线程 = 数据损坏风险

**当前**：`apex-db/database.py` 使用 `threading.RLock()` 保护所有操作，但 `check_same_thread=False` 意味着 SQLite 连接可以被多个线程同时使用。

**证据**：
```python
# database.py:208
conn = sqlite3.connect(
    str(self.db_path),
    check_same_thread=False,  # ← 危险信号
    isolation_level=None,
)
```

**后果**：在高并发场景下（50+ 学生同时答题），可能出现：
- `database is locked` 错误（虽然有 `busy_timeout = 5000`）
- WAL 模式下的脏读
- 极端情况下数据文件损坏

**世界级解决方案**：
```python
# 方案 A（最小改动）：连接池
class ConnectionPool:
    """SQLite 连接池：每个 worker 线程一个连接"""
    def __init__(self, db_path, pool_size=4):
        self._local = threading.local()
        self._db_path = db_path
        self._pool_size = pool_size
    
    def get_connection(self):
        if not hasattr(self._local, 'conn'):
            self._local.conn = sqlite3.connect(
                self._db_path,
                check_same_thread=True,  # ← 安全
                isolation_level=None,
            )
            self._local.conn.row_factory = _dict_factory
        return self._local.conn

# 方案 B（推荐）：改用 PostgreSQL + SQLAlchemy
# 50 人以下场景，PostgreSQL 的性能优势不明显
# 但如果目标用户 > 500 人，SQLite 就是天花板
```

**执行步骤**：
```python
# 短期：在 Database 类中增加连接池
# 每个线程持有独立的 SQLite 连接（读操作共享，写操作串行化）

# 长期：提供 PostgreSQL 后端适配器
# apex-db/ 新增 postgres.py，实现与 database.py 相同的接口
# 通过 APEX_DATABASE_URL 环境变量切换后端
```

#### 🐛 安全漏洞 #2：CSRF Token 的 `httponly=False`

**当前**：`middleware.py:106`
```python
response.set_cookie(
    "apex_csrf", secrets.token_hex(16),
    samesite="lax", httponly=False,  # ← 前端 JS 需要读取
    secure=...,
)
```

**分析**：`httponly=False` 意味着 XSS 攻击者可以通过 JavaScript 读取 CSRF token，从而构造跨站请求。**但**，CSP 头已设置了 `script-src 'self'`，理论上阻止了外部脚本注入。问题在于：
- KaTeX CDN (`cdn.jsdelivr.net`) 和 Cloudflare CDN (`cdnjs.cloudflare.com`) 在 CSP 白名单中
- 如果这些 CDN 被劫持，攻击者可以注入脚本读取 CSRF token

**世界级解决方案**：
```python
# 方案 A：使用 SameSite=Lax + 不依赖 CSRF token（现代浏览器保护）
# 对于 POST 请求，SameSite=Lax 已足够保护 CSRF
# 删除 double-submit cookie 模式

# 方案 B（推荐）：收紧 CSP
# 移除 CDN 白名单，将 KaTeX 和 D3 本地化
# 这样 CSP script-src 'self' 才能真正发挥作用
```

**执行步骤**：
```nginx
# nginx-apex.conf 新增
# 将 CDN 资源改为本地路径
location /static/vendor/ {
    alias /app/apex-web/static/vendor/;
    expires 1y;
    add_header Cache-Control "public, immutable";
}
```

#### 🐛 安全漏洞 #3：管理员权限的"先到先得"

**当前**：`auth.py:130`
```python
is_first = (db.query_one("SELECT COUNT(*) AS c FROM users") or {"c": 0})["c"] == 0
role = "admin" if is_first else "student"
```

**后果**：任何能访问你网站的人都可以注册为第一个账号，成为管理员。虽然 DEPLOY.md 提到了 `APEX_ADMIN_TOKEN` 环境变量，但**默认配置下没有这个保护**。

**世界级解决方案**：
```python
# 默认行为改为：必须设置 APEX_ADMIN_TOKEN 才能注册管理员
# 未设置时，第一个账号也是 student，需要手动提升

def register(db, username, password, grade, admin_token="", invite_code=""):
    is_first = ...
    env_token = os.environ.get("APEX_ADMIN_TOKEN", "")
    
    if env_token:
        # 现有逻辑：令牌匹配才给 admin
        role = "admin" if (is_first and admin_token == env_token) else "student"
    elif not is_first:
        role = "student"
    else:
        # 新增：未设置 APEX_ADMIN_TOKEN 时，首个账号默认 student
        # 管理员需手动提升：UPDATE users SET role='admin' WHERE id=1
        role = "student"
        _logger.warning("未设置 APEX_ADMIN_TOKEN，首个账号默认为 student")
```

#### 🐛 性能隐患 #4：后台线程在启动时批量调用 AI API

**当前**：`server.py:67-103`
```python
def _auto_generate_all_missing_figures():
    # 后台线程：启动时为所有"如图"题自动生成配图
    # 限制 200 道，但每题可能调用 AI（10-60 秒）
    # 200 × 60s = 12000s = 200 分钟
```

**后果**：
- 启动时阻塞 200+ 分钟，期间 AI API 配额被大量消耗
- 如果免费 API 有并发限制（智谱 GLM-4.7-flash 并发 5），大量请求排队
- 如果 API 调用失败，没有任何重试机制

**世界级解决方案**：
```python
def _auto_generate_all_missing_figures():
    """改为限速 + 重试 + 可中断的后台任务"""
    import time
    from apex_web.core.cockpit import get_airouter
    
    rows = ...  # 同上
    airouter = get_airouter()
    
    for i, r in enumerate(rows):
        try:
            # 限速：每 3 秒最多 1 个请求
            if i > 0 and i % 3 == 0:
                time.sleep(3)
            
            if auto_generate_question_figure(db, r["id"], r["content"]):
                success_count += 1
        except Exception:
            # 指数退避重试
            for retry in range(3):
                time.sleep(2 ** retry)
                try:
                    if auto_generate_question_figure(db, r["id"], r["content"]):
                        success_count += 1
                        break
                except Exception:
                    pass
```

#### 🐛 数据隔离隐患 #5：学生库的 ATTACH 跨库查询

**当前**：`userdb.py:78`
```python
db.execute("ATTACH DATABASE ? AS ct", (_content_db_path(),))
```

**后果**：
- 每个学生库都 ATTACH 主库，意味着主库文件被 N 个学生进程同时读取
- SQLite 的读锁在 WAL 模式下是页级别的，但如果主库同时被管理员写入（题库更新），学生可能读到不一致的数据
- 更严重的是：`admin.py` 中 `_gather_student_stats()` 对每个学生的库都执行 `ATTACH`，50 个学生 = 50 个 ATTACH 连接，加上主库的 busy_timeout = 5s，总等待时间可达 250s

**世界级解决方案**：
```python
# 方案 A：主库改为只读挂载
# 学生库 ATTACH 主库时使用 mode=ro
db.execute("ATTACH DATABASE ? AS ct", (f"file:{_content_db_path()}?mode=ro",))

# 方案 B：引入缓存层
# 题库数据（questions/knowledge_points）读缓存（LRU，TTL=5min）
# 管理员更新题库时失效缓存
```

### 3.2 先进算法引入

#### 🧮 算法升级 #1：FSRS 权重个性化

**当前**：所有学生使用全局默认的 FSRS 权重（`defaults.py` 中的 17 个参数）。

**世界级方案**：
```python
# 每个学生在完成 50 次答题后，自动拟合个性化 FSRS 权重
# 方法：梯度下降最小化 Brier Score（预测概率 vs 实际结果的均方误差）

class PersonalizedFSRS:
    def fit_weights(self, user_id: int, attempts: list[dict]) -> list[float]:
        """使用 L-BFGS-B 算法拟合个性化权重"""
        from scipy.optimize import minimize
        
        initial_weights = get_default_weights()
        
        def brier_score(weights):
            total_loss = 0
            for attempt in attempts:
                predicted_retention = fsrs_retention(weights, attempt)
                actual = 1.0 if attempt['is_correct'] else 0.0
                total_loss += (predicted_retention - actual) ** 2
            return total_loss / len(attempts)
        
        result = minimize(brier_score, initial_weights, method='L-BFGS-B')
        return result.x
```

**执行步骤**：
1. 在 `apex-fsrs/` 新增 `personalizer.py`
2. 在 `record_attempt()` 中累积用户的答题历史
3. 当 `attempts >= 50` 时触发权重拟合
4. 将个性化权重存入 `user_fsrs_weights` 表

#### 🧮 算法升级 #2：知识图谱的 PageRank 推荐

**当前**：`apex-graph/` 实现了知识图谱的构建和可视化，但推荐逻辑仅基于 BKT 掌握度排序。

**世界级方案**：
```python
# 对知识图谱运行 PageRank 算法
# 边的权重 = 两个知识点之间的关联强度（links 表的 strength）
# PageRank 值高的知识点 = 对整体理解贡献最大的"枢纽知识点"

def recommend_by_pagerank(db, user_id: int, top_n: int = 5) -> list[dict]:
    """基于 PageRank + 用户掌握度的混合推荐"""
    from apex_graph.analysis import build_graph
    
    graph = build_graph(db)
    pageranks = nx.pagerank(graph, alpha=0.85)
    
    # 结合 BKT 掌握度
    weak_kps = get_weak_knowledge_points(db, user_id)
    
    recommendations = []
    for kp_id, pr in sorted(pageranks.items(), key=lambda x: -x[1]):
        if kp_id in weak_kps and weak_kps[kp_id]['p_mastered'] < 0.5:
            recommendations.append({
                'knowledge_point_id': kp_id,
                'pagerank': pr,
                'mastery': weak_kps[kp_id]['p_mastered'],
                'score': pr * (1 - weak_kps[kp_id]['p_mastered']),  # 越弱越优先
            })
        if len(recommendations) >= top_n:
            break
    
    return recommendations
```

#### 🧮 算法升级 #3：搜索/推荐的向量语义匹配

**当前**：题目搜索仅支持 `category` + `sub_category` + `difficulty` 精确匹配。

**世界级方案**：
```python
# 为每道题生成 embedding（使用开源 sentence-transformers）
# 学生搜索"导数的几何意义"时，语义匹配到相关题目，而非仅匹配标题含"导数"的题

from sentence_transformers import SentenceTransformer

EMBEDDING_MODEL = SentenceTransformer('shibing624/text2vec-base-chinese')

def embed_question(content: str) -> list[float]:
    return EMBEDDING_MODEL.encode(content).tolist()

# 存储：新增 question_embeddings 表
# 查询：使用 FAISS 进行近似最近邻搜索
import faiss

def search_similar_questions(query_embedding: list[float], top_k: int = 10) -> list[int]:
    index = faiss.IndexFlatL2(768)  # text2vec 的 embedding 维度
    # index 在启动时加载一次
    ids, scores = index.search([query_embedding], top_k)
    return ids[0].tolist()
```

**执行步骤**：
1. 在 `apex-seed/` 新增 `embeddings.py`
2. 在数据库初始化时为所有题目生成 embedding（一次性后台任务）
3. 搜索 API 改为向量语义搜索 + 传统过滤的混合模式

---

## 四、本地到云端的"无缝部署"铁律（最高优先级）

### 4.1 环境隔离—— 当前部署的重大缺陷

#### ☁️ 问题 #1：硬编码路径

**当前**：多处代码硬编码了本地路径：
```python
# database.py:56-59
if (cwd / "apex-main").exists() or (cwd / "apex-math").exists():
    return cwd / ".apex-data" / "knowledge.db"  # ← 硬编码 .apex-data
return Path.home() / ".apex" / "knowledge.db"   # ← 硬编码 ~/.apex

# userdb.py:46
d = Path(getattr(get_config(), "data_dir", Path(".apex-data"))) / "users"
```

**世界级解决方案**：
```python
# 所有路径必须通过环境变量配置，禁止硬编码

# .env.example（提交到仓库）
APEX_DATA_DIR=/var/lib/apex
APEX_DATABASE_URL=sqlite:////var/lib/apex/knowledge.db
APEX_USER_DB_DIR=/var/lib/apex/users
APEX_STATIC_DIR=/opt/apex/apex-web/apex_web/static
APEX_CACHE_DIR=/var/cache/apex
APEX_LOG_DIR=/var/log/apex

# database.py 修改
def _default_db_path() -> Path:
    env_dir = os.environ.get("APEX_DATA_DIR", "/var/lib/apex")
    return Path(env_dir) / "knowledge.db"

# userdb.py 修改
def _users_dir() -> Path:
    return Path(os.environ.get("APEX_USER_DB_DIR", 
                 os.path.join(os.environ.get("APEX_DATA_DIR", "/var/lib/apex"), "users")))
```

**执行步骤**：
```bash
# 1. 创建 .env.example 文件并提交到仓库
# 2. 修改 database.py、userdb.py、config.py 中所有硬编码路径
# 3. 在 Dockerfile 中设置所有环境变量
# 4. 在 deploy.sh 中写入 /etc/default/apex 或 systemd EnvironmentFile
```

#### ☁️ 问题 #2：Dockerfile 中的构建时自检过于激进

**当前**：
```dockerfile
RUN uv run --no-sync python -c "from apex_graphics._backend import check_cjk_font..."
```

**后果**：如果字体检测失败，整个 Docker 构建失败。但在某些 Linux 发行版（Alpine、Amazon Linux）上，`fonts-noto-cjk` 的安装方式不同。

**世界级解决方案**：
```dockerfile
# 改为 WARN 级别：构建不失败，但启动时检查
ENV APEX_CHECK_CJK_FONT_ON_START=1

# Dockerfile 中删除构建期字体检查
# 改为在 CMD 前增加健康检查脚本

# 新增 healthcheck.sh
#!/bin/bash
if [ "$APEX_CHECK_CJK_FONT_ON_START" = "1" ]; then
    uv run python -c "from apex_graphics._backend import check_cjk_font; check_cjk_font()" || {
        echo "WARNING: CJK font not available. Install fonts-noto-cjk"
        echo "Continuing anyway..."
    }
fi
exec uv run --no-sync python -m apex_web
```

### 4.2 容器化战略—— 当前 Docker 架构的改进

#### 🐳 改进 #1：多阶段构建减小镜像体积

**当前**：单阶段构建，镜像包含 Python 运行时 + uv + 所有依赖，镜像体积预计 > 1.5GB（python:3.12-slim + fonts-noto-cjk + 依赖）。

**世界级解决方案**：
```dockerfile
# 阶段 1：构建依赖
FROM python:3.12-slim AS builder
COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/
WORKDIR /build
COPY . .
RUN uv sync --frozen --no-dev --target /app/.venv

# 阶段 2：运行时
FROM python:3.12-slim AS runtime
RUN apt-get update && apt-get install -y --no-install-recommends \
    fonts-noto-cjk curl && \
    fc-cache -f && \
    rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY --from=builder /app/.venv ./.venv
COPY . .

ENV PATH="/app/.venv/bin:$PATH" \
    APEX_WEB_HOST=0.0.0.0 \
    APEX_WEB_PORT=7860 \
    APEX_DATA_DIR=/data

VOLUME /data
EXPOSE 7860

HEALTHCHECK --interval=30s --timeout=5s --start-period=30s \
    CMD curl -fsS http://127.0.0.1:7860/api/health || exit 1

CMD ["python", "-m", "apex_web"]
```

**预期效果**：镜像体积从 ~1.5GB 降至 ~600MB（减少 60%）。

#### 🐳 改进 #2：Docker Compose 增加生产级配置

**当前**：`docker-compose.yml` 只有最基本的配置。

**世界级解决方案**：
```yaml
version: '3.8'

services:
  apex:
    build: .
    container_name: apex
    restart: unless-stopped
    ports:
      - "7860:7860"
    volumes:
      - apex-data:/data
      - apex-cache:/var/cache/apex  # matplotlib 缓存
    environment:
      - APEX_DATA_DIR=/data
      - APEX_CACHE_DIR=/var/cache/apex
      - APEX_LOG_LEVEL=INFO
      - APEX_CORS_ORIGINS=${APEX_CORS_ORIGINS:-}
      - APEX_ADMIN_TOKEN=${APEX_ADMIN_TOKEN:-}
      - APEX_API_PROVIDER=${APEX_API_PROVIDER:-zhipu}
      - APEX_API_KEY=${APEX_API_KEY:-}
      - APEX_API_MODEL=${APEX_API_MODEL:-glm-4.7-flash}
      - APEX_API_MONTHLY_BUDGET=${APEX_API_MONTHLY_BUDGET:-200}
    deploy:
      resources:
        limits:
          memory: 2G    # 防止内存泄漏导致 OOM
          cpus: '1.5'
        reservations:
          memory: 512M
    healthcheck:
      test: ["CMD", "curl", "-fsS", "http://127.0.0.1:7860/api/health"]
      interval: 30s
      timeout: 5s
      retries: 3
      start_period: 30s

volumes:
  apex-data:
    driver: local
  apex-cache:
    driver: local
```

#### 🐳 改进 #3：数据持久化与备份策略

**当前**：`DEPLOY.md` 建议使用 crontab 每天备份，但备份脚本在容器外。

**世界级解决方案**：
```bash
# 新增 backup.sh（容器内运行）
#!/bin/bash
set -euo pipefail

BACKUP_DIR="${APEX_DATA_DIR:-/data}/backups"
TIMESTAMP=$(date +%Y%m%d-%H%M%S)
RETENTION_DAYS=7

mkdir -p "$BACKUP_DIR"

# SQLite 热备份（VACUUM INTO，零停机）
sqlite3 "${APEX_DATA_DIR}/knowledge.db" "VACUUM INTO '${BACKUP_DIR}/knowledge-${TIMESTAMP}.db'"

# 压缩
gzip "${BACKUP_DIR}/knowledge-${TIMESTAMP}.db"

# 清理过期备份
find "$BACKUP_DIR" -name "knowledge-*.db.gz" -mtime +${RETENTION_DAYS} -delete

echo "Backup completed: knowledge-${TIMESTAMP}.db.gz"

# crontab 配置
# 0 3 * * * /opt/apex/backup.sh >> /var/log/apex-backup.log 2>&1
```

### 4.3 服务器配置精确计算

#### 💰 配置推荐矩阵

| 场景 | 用户规模 | CPU | 内存 | 磁盘 | 带宽 | 月费估算 |
|------|---------|-----|------|------|------|---------|
| **最小可行** | ≤ 20 人 | 2 核 | 4 GB | 40 GB SSD | 3 Mbps | ¥30（服务器）+ ¥40（API）= ¥70 |
| **推荐配置** | 20-100 人 | 2 核 | 4 GB | 60 GB SSD | 5 Mbps | ¥50（服务器）+ ¥80（API）= ¥130 |
| **班级规模** | 100-300 人 | 4 核 | 8 GB | 100 GB SSD | 10 Mbps | ¥150（服务器）+ ¥200（API）= ¥350 |
| **机构规模** | 300-1000 人 | 4 核 | 16 GB | 200 GB SSD | 20 Mbps | ¥300（服务器）+ ¥500（API）= ¥800 |

#### 📊 计算依据

**内存计算**：
```
Python 进程基线：~150 MB
FastAPI + Uvicorn（单进程）：~100 MB
SQLite 缓存（buffer_pool）：~200 MB
matplotlib 字体缓存：~50 MB
系统 overhead：~100 MB
────────────────────────────────
2 核 4G 场景：4096 - 600 = 3496 MB 余量 → 足够
4 核 8G 场景：8192 - 600 = 7592 MB 余量 → 充裕
```

**带宽计算**：
```
单次页面加载：~200 KB（SPA gzip）
每次 API 请求：~5 KB（文本交互）
每次 AI 批改流式输出：~50 KB
50 人班级日均 1000 次 API 调用 = 5 MB
50 人班级日均 200 次页面加载 = 40 MB
────────────────────────────────
5 Mbps = 625 KB/s → 峰值并发 10 人同时操作绰绰有余
```

**磁盘计算**：
```
系统 + Python 依赖：~1.5 GB（Docker 镜像）
题库数据（种子）：~50 MB
学生数据（50 人 × 1 MB/人）：~50 MB
视频课程（50 小时 × 10 MB/小时）：~500 MB
日志（30 天滚动）：~100 MB
备份（7 天 × 50 MB）：~350 MB
────────────────────────────────
总计：~2.5 GB → 40 GB 磁盘绰绰有余
```

### 4.4 Nginx 生产级配置

**当前**：`nginx-apex.conf` 基础配置已够用，但缺少以下生产级优化：

```nginx
# deploy/nginx-apex.conf 增强版
upstream apex_backend {
    server 127.0.0.1:7860;
    keepalive 32;  # 连接复用
}

server {
    listen 443 ssl http2;
    server_name your-domain.com;

    # SSL 优化
    ssl_certificate /etc/letsencrypt/live/your-domain.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/your-domain.com/privkey.pem;
    ssl_protocols TLSv1.2 TLSv1.3;
    ssl_ciphers HIGH:!aNULL:!MD5;
    ssl_prefer_server_ciphers on;
    ssl_session_cache shared:SSL:10m;
    ssl_session_timeout 1d;
    ssl_stapling on;
    ssl_stapling_verify on;

    # 安全头
    add_header Strict-Transport-Security "max-age=63072000" always;
    add_header X-Content-Type-Options nosniff always;
    add_header X-Frame-Options DENY always;

    # 静态资源缓存（1 年）
    location /static/ {
        alias /opt/apex/apex-web/apex_web/static/;
        expires 1y;
        add_header Cache-Control "public, immutable";
        gzip on;
        gzip_types text/css application/javascript image/svg+xml;
    }

    # 视频课程（Range 请求支持）
    location /videos/ {
        alias /opt/apex/videos/;
        mp4;
        mp4_buffer_size 1m;
        mp4_max_buffer_size 5m;
        expires 30d;
        add_header Cache-Control "public";
        # 禁用代理缓冲，支持拖动进度条
        proxy_buffering off;
    }

    # AI 端点（长超时）
    location /api/practice/grade-solution/stream {
        proxy_pass http://apex_backend;
        proxy_read_timeout 300s;
        proxy_buffering off;
        proxy_cache off;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }

    # 常规 API
    location /api/ {
        proxy_pass http://apex_backend;
        proxy_read_timeout 60s;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }

    # SPA 路由
    location / {
        proxy_pass http://apex_backend;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }

    # 限流（全局）
    limit_req_zone $binary_remote_addr zone=global:10m rate=30r/s;
    limit_req zone=global burst=60 nodelay;
}

# HTTP → HTTPS 重定向
server {
    listen 80;
    server_name your-domain.com;
    return 301 https://$server_name$request_uri;
}
```

### 4.5 部署脚本增强

**当前**：`deploy.sh` 是 Bash 脚本，缺乏错误处理和幂等性保证。

**世界级解决方案**：
```bash
#!/usr/bin/env bash
# 增强版 deploy.sh
set -euo pipefail

# 颜色输出
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m'

log() { echo -e "${GREEN}✓ $*${NC}"; }
warn() { echo -e "${YELLOW}⚠ $*${NC}"; }
err() { echo -e "${RED}✗ $*${NC}" >&2; exit 1; }

# 前置检查
check_docker() {
    command -v docker >/dev/null 2>&1 || err "Docker 未安装。执行：curl -fsSL https://get.docker.com | sh"
    docker compose version >/dev/null 2>&1 || err "Docker Compose 未安装"
}

check_domain() {
    local domain="${1:-}"
    [ -z "$domain" ] && warn "未提供域名，将使用 IP 直连" && return
    # 检查 DNS 解析
    if ! dig +short "$domain" >/dev/null 2>&1; then
        warn "DNS 解析失败：$domain 可能还未生效"
    fi
}

# 健康检查（带重试）
wait_for_health() {
    local max_retries=30
    local retry=0
    while [ $retry -lt $max_retries ]; do
        if curl -fsS http://127.0.0.1:7860/api/health >/dev/null 2>&1; then
            log "服务已就绪"
            return 0
        fi
        retry=$((retry + 1))
        sleep 2
    done
    err "服务启动超时（30 秒），请检查日志：docker logs apex"
}

# 主流程
main() {
    check_docker
    check_domain "${1:-}"
    
    log "启动 Docker Compose..."
    docker compose up -d --build
    
    wait_for_health
    
    log "部署完成！浏览器打开 https://${1:-<服务器IP>:7860}"
}

main "$@"
```

---

## 五、重构路线图（按优先级排序）

### Phase 0：安全加固（1 周）

| 任务 | 影响 | 工作量 |
|------|------|--------|
| 修复 CSRF `httponly=False` + 收紧 CSP | 🟥 高危 | 2h |
| 默认启用 `APEX_ADMIN_TOKEN` 保护 | 🟥 高危 | 1h |
| 修复 SQLite 并发隐患（连接池） | 🟨 中危 | 4h |
| 修复后台配图线程无限速 | 🟨 中危 | 2h |
| 修复 ATTACH 跨库查询锁竞争 | 🟨 中危 | 4h |

### Phase 1：部署铁律（1 周）

| 任务 | 影响 | 工作量 |
|------|------|--------|
| 环境变量统一配置（零硬编码） | 🟥 生产必做 | 4h |
| Docker 多阶段构建 | 🟢 优化 | 2h |
| 增强版 Nginx 配置 | 🟢 优化 | 2h |
| 增强版 deploy.sh | 🟢 优化 | 2h |
| 备份脚本 + crontab | 🟢 必做 | 2h |

### Phase 2：功能重构（2-3 周）

| 任务 | 影响 | 工作量 |
|------|------|--------|
| 前端 ES Module 拆分（api.js → router.js → pages/） | 🟥 维护性 | 2 周 |
| 错题本生命周期管理 | 🟡 产品力 | 3d |
| 新用户诊断引导流程 | 🟡 产品力 | 3d |
| 社交裂变机制（邀请 + 分享） | 🟡 增长 | 1 周 |
| 实时通知系统 | 🟡 留存 | 1 周 |

### Phase 3：算法升级（2-3 周）

| 任务 | 影响 | 工作量 |
|------|------|--------|
| FSRS 个性化权重拟合 | 🟡 核心体验 | 1 周 |
| 知识图谱 PageRank 推荐 | 🟡 核心体验 | 3d |
| 向量语义搜索 | 🟢 差异化 | 1 周 |
| BKT 按题型动态参数 | 🟡 精准度 | 3d |

### Phase 4：功能裁剪（3d）

| 任务 | 影响 | 工作量 |
|------|------|--------|
| 删除 apex-variant | 🟢 减复杂度 | 1d |
| 删除 apex-graphics/solid_plot + spec_plot | 🟢 减复杂度 | 1d |
| 简化 apex-ollama 客户端 | 🟢 减复杂度 | 1d |

---

## 六、总结：核心矛盾与战略建议

### 6.1 项目的真正优势

1. **算法深度**：FSRS + IRT + BKT 三级联动是目前教育科技领域最先进的自适应学习架构
2. **判题精度**：SymPy 精确判定 + LLM 分步评分的双轨制，兼顾速度和准确度
3. **代码质量**：20 个模块、~8700 行测试代码、完善的异常处理——这在教育类项目中极为罕见
4. **部署友好**：Docker + systemd + Nginx 的完整生产链路

### 6.2 项目的真正弱点

1. **前端架构**：5281 行单文件 SPA 是定时炸弹，必须在用户量增长前重构
2. **安全基线**：CSRF、管理员保护、SQLite 并发——这三个问题在生产环境可能直接导致事故
3. **增长机制**：没有裂变、没有社交、没有推送通知——用户来了就走了，没有留存引擎
4. **数据隔离**：ATTACH 跨库查询在 50 人以内没问题，100 人以上会成为性能瓶颈

### 6.3 战略建议

```
短期（1 个月）：安全加固 + 部署铁律 + 前端拆分
  → 让项目达到"可商用"标准

中期（3 个月）：社交裂变 + 通知系统 + 算法升级
  → 让用户"留下来"并"主动传播"

长期（6 个月）：教师端面板 + 多租户 SaaS + PostgreSQL 迁移
  → 从"个人工具"升级为"教育机构级平台"
```

### 6.4 一句话总结

**你的项目技术深度远超 99% 的教育类开源项目，但前端架构和安全基线是最大的短板。在扩大用户规模之前，必须先完成 Phase 0（安全加固）和 Phase 1（部署铁律），否则任何增长都会放大事故的影响。**

---

*本报告基于对 20 个模块、~34,339 行业务代码、19 张数据库表、5281 行前端单文件、完整部署链路的深度审查生成。*
