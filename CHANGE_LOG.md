# Project Apex — 深度改造日志

## v7.0 — 2026-07-17 · SaaS 转身：纯云端 AI 瀑布链 + HO-DINA + 大瘦身

> 商业模式转向 B2B2C 云端 SaaS（机构按学生账号订阅），据此重构：砍掉一切
> 私有化/本地/GPU 依赖，AI 全面云端化，自适应引擎升级为 HO-DINA，题库治理
> 工具链落地。测试 **852 通过 + 1 跳过全绿**。两项需外部依赖的工作出了落地
> 方案未盲改：PostgreSQL 迁移（需运行实例）、348 题批量治理（需 API 额度触发）。

### ☁️ AI 链路纯云端化（最大改动）

- **移除 apex-ollama 整包 + cockpit.py 全部本地推理逻辑**（~350 行：`_decide_local`/
  `_complete_ollama`/`_probe_memory`/`workhorse`/`LOCAL_*`/低内存探测）。provider
  只剩 `api`/`none`，无 GPU 依赖。
- **多供应商瀑布链**：智谱 GLM-4.7-Flash（免费主力）→ DeepSeek-V4-Flash（兜底）
  → DeepSeek-V4-Pro（压轴/出题入库）→ Gemini-2.5-Pro（证明题 task_type=proof）。
  `decide()` 按任务+难度生成候选链存入 fallback_context，`_complete`/`chat_stream`
  失败时逐档降级。只配免费 GLM Key 即全链路可用；补副 Key 后自动加档。
- Key 云原生：主 Key + `deepseek_api_key`/`gemini_api_key`，优先环境变量
  （`APEX_DEEPSEEK_KEY`/`APEX_GEMINI_KEY`）注入，设置页可填。config 删
  `ollama_*`/`prefer_local_model`/`api_overflow_threshold`，加 `embed_provider`。

### 🗑 大瘦身（删除清单）

- **部署资产**：Dockerfile / DEPLOY.md / docker-compose.yml / deploy/ 全删（不再私有化）。
- **apex-crypto 整包**：Key 落盘改 base64 混淆（云端首选 env 注入），
  resource_pack 的 sha256 内联 hashlib。**代价**：v6.x AES 加密的存量 Key 文件
  无法再解密 → 首次运行提示重填（一次性）。
- **apex-achievements 整包 + 成就页 + api**（成就系统下线；XP 数据保留驱动报告）。
- **apex-plot.js + geo3d.js**（函数绘图/3D 画板，备份在 scratchpad/deleted-v7/）。
  ⚠️ **注意**：geo3d.js 是本轮早些时候刚按你要求重做的；这次精简方案又列入删除，
  我已备份，若属误删一句话即可恢复。题目配图仍走静态图管线。
- **拍照 OCR 录题**（mistakes photo-capture 端点+前端）→ 改「手动录错题」（题干搜索去重）。
  视觉模型仍用于配图质检与扫描 PDF 导入。
- **邀请码自助注册**（core/auth + /admin/invite + 前端）→ SaaS 由机构后台建号；
  首账号仍是管理员引导。

### 🧠 自适应引擎：BKT + IRT → HO-DINA

- 新建 `apex_adaptive/cognitive_diagnosis.py`（HO-DINA 高阶 DINA 在线认知诊断），
  删除 `bkt.py` + `irt.py`。解决三个痛点：**单题多知识点**（Q 矩阵合取门）、
  **冷启动**（高阶能力 θ 给知识点掌握概率 σ(θ−b) 先验）、**可解释归因**
  （答错时按"其余必备技能是否掌握"分配责任，薄弱技能多背锅）。
- `AdaptiveEngine.record_answer(...)` 对外签名不变（practice.py 零改动 drop-in），
  持久化仍走 user_ability(θ) + user_knowledge_states(p_mastered)。17 例新回归。

### 📚 题库治理工具链（P0 数据地基）

- 新建 `core/content_tagger.py`：12 大高考模块分类归一、LLM 结构化标注
  （知识点/难度/题型）、解答题 Rubric 分步评分细则生成、`run_batch` 批处理
  （dry_run 只算不写、only_missing 增量省额度）。纯函数全离线单测（6 例）。
- 运行脚本 `scripts/govern_question_bank.py`（管理员触发，消耗 API 额度真刷库）。
- 语义去重 `dedup.py` embedding 从本地 nomic-embed-text **切云端智谱 embedding-3**
  （走 AI 路由供应商凭据，无 Key 自动降级 difflib）。

### 📋 未盲改（出方案，待外部依赖）

- **PostgreSQL 迁移**：`docs/POSTGRES_MIGRATION.md` 全套蓝图（单 attempts 表+user_id
  索引、删 ATTACH 多库、Redis 会话/限流/复习队列、方言差异清单、分阶段可回滚）。
  900+ 测试以 SQLite 为前提，需你起好 Postgres 实例后专门落地。
- **家长 PDF 周报 → 微信分享卡片**：周报功能**保留可用**；微信卡片需你的公众号/
  SDK 才能建，删掉可用功能换未建功能是净损失，故未动。
- **视频课程模块**：core/courses.py 含核心 `ensure_content_schema`（建全部内容表），
  video 端点与地基交织，需专门外科拆分，本轮未动（避免连累建表地基）。

## v6.4 — 2026-07-17 · 3D 几何重做 + 教师看板修复 + 布局真重构

> 用户三连指令："3D 几何体交互用不了修复重做 / 教师模块学期看板服务器错误 /
> UI 你只改了颜色根本没重构界面，我需要重构"。三件事全部落地，浏览器实测通过，
> 测试 911 → 914 通过 + 1 跳过（补教师端首个回归覆盖）。

### 🧊 3D 几何体交互：从"从未真正工作过"到重做

- **两个致命 bug 叠加导致功能全程不可用**：①`initGeo3DIfNeeded` 读
  `S.currentQuestion`（不存在，真名 `S.question`）→ 初始化永远第一行早退；
  ②即便早退修好，`schedule()` 用 `requestAnimationFrame` 画首帧，标签页在
  后台时 rAF 被浏览器节流不触发 → 画布恒空白。首帧改**同步 render()**，
  rAF 只用于交互期合并重绘。
- **geo3d.js 整体重写**（零依赖 Canvas）：从题面解析几何体类型 + 顶点标签
  （正方体 ABCD-A₁B₁C₁D₁ / 三棱锥 P-ABC / 四棱锥 P-ABCD / 三棱柱 / 圆柱 /
  圆锥 / 球，共 7 类，正则抽 `P-ABCD` 式命名）；**画家算法**按面法向判可见性，
  被遮挡的棱画虚线（高中教材惯例）、可见棱实线压顶；顶点标签沿离心方向外推
  防压线；主题色实时读 CSS 变量（暗/亮秒切时主动重绘）；拖拽旋转 + 滚轮/
  双指缩放 + 双击复位 + 触控。
- 清除 practice.js 里与 geo3d.js **同名的顶层 const 重复声明**
  （`SOLID_GEOMETRY_KEYWORDS` 等）——geo3d.js 先加载，重复 const 会让整个
  practice.js 解析失败白屏。

### 🧑‍🏫 教师学情看板 500 根治

- **架构性错误**：`/teacher/class-performance` 与 `/teacher/intervention`
  按"单库多用户 + `attempts.user_id`"写成，但本项目是**每学生一个独立
  SQLite**（attempts/daily_records/user_knowledge_states 都不带 user_id，
  整库即用户）→ 主库查 `a.user_id` 必抛 `no such column` → 每次打开看板 500。
- **照 admin.py 的只读遍历模式重写**：题目属性（题型/分类）从主库一次取
  映射，逐个学生库读 attempts/daily/掌握度，Python 侧聚合（题型正确率 /
  周趋势 / 共性弱点 / 知识点掌握度）。intervention 同样改读各学生个人库的
  薄弱知识点。前端题型显示中文名、`prompt()` 换 `promptDialog`（留空=全班）。
- 教师端此前**零测试覆盖**（正是 500 活到今天的原因）——补 3 例回归锁死。

### 🎨 UI 布局真重构（不止调色）

- **首页 dashboard 改主副两栏工作台**：不再是一长条纵向堆叠。左主栏承载学习
  流程（今日计划 → 快速开始 → 模块掌握度 → 学习画像），右轨承载工具与洞察
  （专注计时 → 可挽回分数环 → 高频错题 TOP5）；窄屏 <1024px 自动栈化单栏。
- **练习页改双栏工作台**：左主栏是解题面（题目 + 作答 + 反馈 + 分步），
  右轨是**粘性工具箱**（函数绘图 + 作答小贴士）——绘图不再挤在题目下方需
  一路下滚。内容区最大宽度 1160→1280 容纳两栏；`.practice-grid`
  minmax(0,1fr)+320px，`.practice-rail` sticky。
- 补全从未定义过的 `--surface-raised` 变量（教师工作台/3D/练习分步校验区
  共 6 处引用，此前背景静默透明）。

## v6.3 — 2026-07-16 · UI 设计系统 v3：专业但有生命力（v2 被裁定"没有颜色"）

> v2 去花哨矫枉过正——全站只剩灰底 + 单一墨蓝。v3 让色彩承担**功能识别**
> 而非装饰：认知心理学底线全部保留（无流光/弹跳/装饰动效、红色只表达错误、
> 动效 ≤200ms、prefers-reduced-motion 尊重），变量名零改动（16 个页面脚本的
> 内联样式全部兼容）。浏览器实测深浅双主题 + 练习页 KaTeX + 控制台零错误。

- **色彩配方**：深靛蓝基底（#0f1320 系，不再是死灰）/ 冷调纸白浅色主题；
  7 个功能色相（blue/emerald/rose/amber/violet + 新增 cyan/orange）+ 每色一个
  10-14% 透明度 soft tint 变量（芯片/选中态底色）+ 单一品牌渐变
  `--grad-primary`（靛蓝→紫，同族不跳色）。
- **功能识别色**：侧栏每个页面固定色相（图标常亮 + 选中态同色 tint 底 +
  2.5px 左指示条）——练习=翠绿、训练舱=紫、错题本=玫红、考试=橙……一眼
  可分辨身处哪个功能区；工具组保持中性灰不抢权重。
- **分层环境光**：body 顶部两团极低透明度蓝/紫径向渐变（静态无动效），
  header 改毛玻璃（backdrop-blur + 半透明底）。
- **组件升级**：主按钮/品牌块/头像/XP 条/聊天用户气泡走品牌渐变；
  `.section-title` 带渐变色条（全站 47 处即刻获得视觉锚点）；进度条静态渐变；
  AI 徽章三态 tint 底；卡片补投影 + 圆角 10→12px；新增 `.icon-chip` 工具类。
- **首页布局刷新**（dashboard.js）：英雄区渐变洗底 + 问候升 1.3rem；高考
  倒计时改紫色身份面板（仍非红色）；四项统计各配功能色（XP 蓝/连续 amber/
  待复习青/错题玫红）；五个快捷入口改"彩色图标芯片 + 文案"横排布局。
- **登录页**：渐变品牌块 + 双色环境光背景 + 渐变主 CTA。
- 意外收获：v6.2 密钥迁移在预览实例首次触发成功（machine.secret 已生成、
  两个 .enc 重写为 gcm2），**预览进程从此也能解出 API Key**（旧指纹方案下
  预览环境恒解不开的历史问题随之消失），AI 徽章实测显示"API 就绪"。
- 测试 202（apex-web）全绿；全站 JS `node --check` 通过。

## v6.2 — 2026-07-16 · 45 项审计核销：安全根治 + AI 质量闸 + 导入去重升级

> 第二份外部审计（45 项）逐条核实：**8 项证伪**（CORS 通配、FSRS 造假、XP 边界
> 重叠、keep_token 误导、画像标签、FSRS 五档、苏格拉底缺失、AIRouter reset）、
> 3 项 v6.1 已修（LaTeX 双解析器、retrievability、分步批改）；其余属实项全修 +
> 4 个新功能落地。测试 892 → **911 通过 + 1 跳过全绿**（新增 19 例回归）。
> 浏览器实测：viewport 缩放/密码弹窗/草稿箱/键盘选项/审计页全链 OK。

### 🔐 P0 安全根治

- **CSRF 从"只查 cookie 存在"升级为 double-submit 恒时校验**：写请求
  （POST/PUT/DELETE/**PATCH**——旧版漏了 PATCH）必须携带与 `apex_csrf` cookie
  一致的 `X-CSRF-Token` 头（`secrets.compare_digest`）；SameSite=Lax 保留为第一层。
  前端 3 处绕过 `api()` 的裸 fetch（SSE 训练舱/流式批改/拍照上传）补齐令牌头。
  cookie 保持 httponly=False——double-submit 模式定义如此，token 非会话凭证。
- **500 响应脱敏**：不再回传 `str(exc)`（SQL 报错会泄露表名/列名/服务器绝对
  路径），只留 request_id 对照服务端日志。
- **登录防爆破锁定落库**（auth_throttle 表）：重启不再清零；**邀请码共用同一套
  锁定**（此前明文比对可无限枚举）+ 恒时比较 + 最短 8 位（自动生成升 8 位 hex）。
- **首管理员引导修复**：`APEX_ADMIN_TOKEN` 已设置 → 首账号须令牌匹配；未设置 →
  首个注册者即管理员（此前"一律 student + 手工 UPDATE"让零配置部署根本没有
  管理员可用）。管理员重置密码同时吊销目标用户全部会话。
- **移动端解锁缩放**：viewport 去掉 `maximum-scale=1.0, user-scalable=no`
  （手机看复杂公式无法放大，违反 WCAG）。
- **密钥派生稳定化（根治"系统更新即失钥"）**：加密 Key 的派生源从易变设备
  指纹（内核版本/MAC/CPU 核数）改为数据目录内一次性生成的随机
  `machine.secret`（0600）。系统升级/换网卡/VM 扩容全部免疫；整个数据目录
  拷到新机即可恢复；存量 v1 密文首次读取自动迁移（解密成功才回写，失败不动原文件）。
- **纵深防御**：除 auth/branding 外全部业务 router 挂载时显式声明
  `require_login` 依赖——中间件顺序再怎么变，隐私端点也各自拒绝匿名。

### 🧰 P1 体验修复

- **设置页 60 秒静默清空表单**：全局定时器不再在 settings 页触发
  `load_settings()`（会用服务端配置回填整张表单，吞掉正在填写的 API Key）。
- **`.spinner` 补 CSS**（全站十余处引用、类从未定义，加载中看似卡死）。
- **密码输入弃用原生 `prompt()`**：新增通用 `promptDialog()`（真
  `<input type="password">` + autocomplete 标注，密码管理器可识别），改密码
  升级为三字段弹窗（含二次确认），管理员重置密码同步切换。
- **选择题键盘可达**：选项加 `role=radio/checkbox + tabindex=0 + aria-checked`
  与 Enter/Space 键盘事件（此前纯 `<div onclick>` 键盘/读屏完全不可用）。
- **解答题草稿箱**：作答输入自动本地暂存（防抖 400ms，按用户+题目隔离），
  刷新/切题/误关不再丢；提交成功自动清除，30 天陈旧草稿自动 GC。
- **SSE 断连取消推理**：训练舱与流式批改两个 SSE 端点加取消事件——客户端
  断开时 worker 停止消费上游流、Ollama/API 侧随即中止生成（此前反复断连
  重连可把本地推理槽全部占满 = 本地 DoS）。

### 🤖 AI 质量与路由

- **出题自洽校验**（answers-agree）：AI 生成题入库前，让模型**独立重解**整批
  题（一次批量调用），答案经 apex-math 等价引擎比对，"确认不一致"的题一律
  丢弃并留痕；校验器自身故障放行不瘫痪功能。
- **学生 AI 出题日配额**（20 次/天，管理员不限）：保住"空模块现场出题"核心
  体验的同时，堵住共享题库被低质量题灌爆的口子。
- **智能分槽路由**：`decide()` 按"任务类型 + 题目难度"自动分流——默认 fast
  （高频低价），难度 ≥ 4（压轴）判题/对话、出题入库、几何规格升 strong；
  deepseek 预设 strong=V4-Pro / fast=V4-Flash（zhipu 免费档两槽同模型不受影响）。
- **降级可感知**：API 运行时失败降级本地后，就地改写 RouteDecision 并置
  `degraded` 标记，同步/SSE 响应透传；训练舱聊天区插入"本条回答已由本地模型
  完成"提示，学生不再对质量突降一头雾水。
- **注入防护增强**：中文注入话术模式（"忽略之前的指令/越狱模式"等）+ 零宽
  字符归一（防打散绕过）+ base64 长块检测（≥100 连续字符判编码走私）。
- **苏格拉底引导默认开启**（新用户默认 on，可自行关闭），提示词升级为
  三级提示阶梯（方向 → 方法 → 关键一步），学生坚持要答案时给完整解 +
  同型小题。

### 📥 题库导入升级（Word + 语义去重）

- **Word 公式保真**：pandoc 可用时 docx 走 OMML→LaTeX 转换（Docker 镜像已
  内置）；未装则 python-docx 兜底升级为**按文档序收集 w:t + m:t**（此前
  `paragraph.text` 会整段丢掉数学公式）+ 表格内容提取。python-docx 正式进依赖。
- **三级查重**：规范化精确一致 → **Embedding 语义相似度 ≥ 0.95**（Ollama
  nomic-embed-text，向量落库缓存 question_embeddings 表，补算带 20s 时间预算）
  → difflib ≥ 0.9 兜底；Embedding 不可用自动降级、10 分钟静默重试。
  入库响应带 dedup_mode 与查重明细。

### 📊 合规与心理学

- **管理操作审计日志**（admin_audit_log 表 + `GET /api/admin/audit-log` +
  管理看板"操作审计"页）：改角色/重置密码/停启用/邀请码/品牌/AI 配置/题目
  增删改全部留痕（时间/操作者/对象/摘要/IP），只增不删；绝不记录密码与 Key。
- **预测低置信降级展示**：样本 < 30 时不再显示 2.6rem 大号具体分数，主展示
  改为区间 + "做题数据还不多"平静说明（高三焦虑管理）。
- **薄弱模块高考分值加权**：修复"分类名不规范 → 254 道题权重全部回退 0.5"
  的实际缺口——新增 `gaokao_weight()`（分类名归一 → 新高考模块分值权重表），
  同样 60% 正确率下圆锥曲线优先于复数。
- 配置健壮性：环境变量类型转换加安全护栏（int 字段给 "3.5" 截断取整、坏值
  忽略并告警，不再炸配置加载）；BKT 落库省一次冗余 SELECT。

### 📋 审计证伪存档（防止同类报告反复拉扯）

1. **CORS `allow_origins=["*"]`**：不实——是显式 localhost 列表 + 环境变量覆盖。
2. **FSRS retrievability 造假**：v6.1 已证伪（复习后 R=1 数学正确，统计走实时计算）。
3. **XP 难度权重边界重叠**：区间半开无重叠，且 XP 不经过 IRT b 值。
4. **keep_token 全量吊销**：API 层一直传当前会话，语义正确。
5. **画像"粗心型"标签**：v5.5 已改为三项纯事实统计，标签不存在。
6. **FSRS 五档决策**：复习页 v5.4 起就是四档。
7. **无苏格拉底模式**：guided_mode 早已存在（本轮升级为默认开 + 提示阶梯）。
8. **AIRouter 漏 reset 配置不生效**：config property 每次访问读活配置，无需 reset。
9. **2D 几何生成缺失**：v6.0 已有完整"LLM 参数提取 + 确定性渲染"管线
   （spec_plot/auto_plot/apex-plot.js 交互画板），与审计建议方案同构。

## v6.1 — 2026-07-16 · 审计核销 + 步骤校验根治 + UI 全面去花哨（设计系统 v2）

> 外部审计报告 14 项逐条核实：6 项证伪（venv 实为 Python 3.14.6 全依赖可用、
> question_figures 在 ensure_content_schema 建表、复习后 retrievability=1.0 数学上
> 正确且仪表盘走 stats.py 实时计算、_engine where 全部内部字面量+占位符、
> 改密码并不会登出、pyvis CDN 未被 Web 用到）；其余属实项全修；另发现并修复
> 审计**没查出来**的 4 个更严重问题。测试 892 通过 + 1 跳过全绿。

### 🔥 审计之外的真雷（比报告里任何一条都严重）

- **练习页整页瘫痪**：`practice.js` 的 `function render_practice() {` 声明行在此前
  某次编辑事故中整行丢失 → 孤儿函数体 + 145 行多余 `}` = 浏览器解析失败，
  **整个文件零执行**、练习页白屏。已补回函数头。
- **步骤校验从未生效**：web 版 `step_checker` 两处致命缺陷——`(r"\left|", …)` 的
  `|` 未转义（空串交替，任何输入都被搅成 `Abs(xAbs(+…` 乱码）；`\log_{a}` 规则
  替换串引用不存在的分组 `\2`（Python 3.12+ 模板编译期抛 PatternError）。两者叠加
  使 SymPy/数值两级校验 100% 静默降级文本相似度。**重写**：统一复用 apex-math
  解析器 + 多维等价引擎，方程走"保持解集"、不等式走"移项比值判向"（乘负数变号
  可判）；新增 17 例回归测试锁死（此前该模块零测试覆盖——这正是两个雷活到今天的原因）。
- **plot_triangle 角度标注必崩**：调用 `_draw_angle_arc(..., color=dark)` 传了不存在的
  参数（应为 `dark=dark`），`show_angles=True` 一直抛 TypeError。
- **Database 建连丢了 mkdir**：v5.9 连接重构把父目录创建丢了，新路径建库直接
  "unable to open database file"；另 `close()` 一个从未打开的库反而会为做 WAL
  checkpoint 强行建连报错（checkpoint 现在只对已存在的连接做）。

### ✅ 审计属实项修复

- **等价性校验定义域感知**（方向裁决设计）：`check_equivalence` 保持"公共定义域上
  取值一致"判等价（约分 `(x²-1)/(x-1)→x+1`、`e^{ln x}→x` 这类老师接受的放大定义域
  变形不误伤），但把采样中"一侧有定义另一侧无定义"的点**完整记录**进
  `details["domain"]`；知道推导方向的步骤校验据此把**缩小定义域**的变形
  （`log(x²)→2log(x)` 丢 x<0，解题丢解）判非法。浏览器实测两个方向都正确。
- **BKT `update_with_type` 参数恢复挪进 try/finally**（update 抛异常不再污染实例）。
- **角度弧画劣弧**：CCW 扫角 >π 时换方向，钝角/顺时针顶点序不再画到角外侧。
- **抽题回退保新题**：`pick_practice_questions` 新题不足时先收全部新题、缺口再从
  已做题补齐（旧逻辑整体放宽重抽，白丢新题多出重复）。
- **改密码不再借道 login()**：core 层新增 `change_password` 直接 bcrypt 比对
  （不再凭空建/销临时会话），成功后**吊销本人其他设备会话**（当前会话保留）；
  防爆破沿用同一锁定计数。
- **删除死代码 `promote_to_admin`**（全仓零调用、只检查环境变量存在性的坑；
  真实提权走 admin.py 且有 require_admin）。

### 🧪 测试基建修复

- apex-web conftest 的 `sys.modules["apex_graphics.spec_plot"]` 全局 mock 拆除
  （整仓单进程 pytest 里泄漏进 apex-graphics 用例；spec_plot 现真实存在），
  figure 用例改走真实渲染管线（generate→serve 全链 200）。
- apex-ollama 3 例测试对准的是删掉的旧 API（`timeout=`/`is_available`/`list_models`），
  且 patch 模块级 `httpx.get` 拦不住实例客户端（本机 Ollama 在跑就假红）——
  重写为 7 例 patch 实例方法的离线用例；client 补 `base_url`/`model` 只读属性。
- apex-main `test_db_failure` 改为"目录占位库路径"的真失败场景（连接按线程惰性
  重建后，close 再查询本就该透明重连）。

### 🎨 UI 设计系统 v2（用户裁定：给高中生不是给小学生，现版"丑陋无比"）

- **设计原则落地为代码注释**（index.html 样式头）：①Mayer 一致性——学习界面
  去掉全部装饰动效（发光/玻璃拟态/渐变按钮/流光进度条/浮动呼吸动画/涟漪/
  逐卡错峰入场），动效只留一个 180ms 状态淡入 + `prefers-reduced-motion` 全局尊重；
  ②考试焦虑管理——高考倒计时从**血红 2.6rem 大数字**改为中性事实呈现，红色
  只保留"错误"一个语义；③成长型反馈——判错面板低饱和平静措辞，"太棒了！"
  改"答对了 +XP"；④尊重青少年——"今天也要加油喵/哦"删除，问候按时段
  （早上好/下午好/晚上好+称呼）。
- **全站 ~400 个装饰 emoji 清扫**（脚本白名单保留功能符号 ✓✗★☆▶▼）：侧栏本就是
  SVG 图标，页面标题/按钮/区块头/toast 全部纯文字化；空图标容器同步移除。
- **调色板整体降饱和**：暗色中性灰基底（不再蓝调发黑），主色收敛为单一墨蓝；
  84 处内联 rgba 旧色值批量映射到新调色板（透明度语义不变）；粉/紫收敛。
- **浅色主题成为一等公民**（教室投影场景）：新增顶栏日/夜切换按钮（此前只有
  设置页里的偏好项），首次访问跟随系统 `prefers-color-scheme`。
- 交互修正:切页去掉人为 300ms 双段延时（即时渲染+一次淡入）；卡片不再全体
  hover 浮起（容器≠按钮，只有可点的 quick-action 有边框反馈）；`.tag` 补基础
  样式（此前完全裸奔）；AI 引擎徽章加状态点（绿=就绪/黄=未就绪/灰=离线）；
  KaTeX 加载失败从只写 console 改为用户可见 toast。

## v6.0 — 2026-07-15 · 图形引擎跃迁：前端交互渲染 + 识别器重写 + 批量场景配图归位

> 13 个改点全量落地（含方案修正）。测试 927 通过+1 跳过全绿（新增 ~73 例）。

### 🚀 战略升级：apex-plot.js 前端交互式图形引擎（改点 5/7/10）

- **弃用 mafs 方案**（需 React+构建步骤，与"无构建、离线私有化"底线冲突），自研
  `static/js/apex-plot.js`：零依赖 Canvas 引擎（~700 行），表达式编译器
  （tokenize→shunting-yard→RPN）+ 全图元渲染（函数/分段/极坐标/参数方程/圆/椭圆/
  双曲线/抛物线/直线/点/向量/多边形/服务端采样兜底）。
- 交互对标 Desmos：滚轮缩放**锚定光标**、拖拽平移、**双指捏合+单指拖**（触控）、
  悬停十字线+最近曲线取值吸附、双击/⌂ 复位、x 缩放后 y 自适应重算、
  **自由参数自动出滑块**（`a*x^2+b` → a/b 滑块实时拖动）、逐条描线入场动画、
  高度随容器自适应、颜色实时读 CSS 变量（暗/亮主题秒切）。
- 练习页「函数绘图」工具整体换引擎：优先**纯客户端**编译求值（零延迟缩放、离线可用），
  客户端不认识的写法回落服务端 SymPy 采样（curve 图元）。320px 固定高、只缩 x、
  无触控、无取值的旧 canvas（~150 行）删除。

### 🧠 auto_plot 识别器重写（改点 1/2/11）：一次识别、两路输出

- 新架构：`normalize_math_text`（LaTeX \frac/\sqrt/^{}、Unicode x²、全角符号、
  丢反斜杠的 `alnx`→`a*ln(x)`、`cosθ`→`cos(theta)` 全部折算 ASCII）→
  `recognize()` 产出结构化图元 → `auto_plot()` 渲染静态图 / `figure_json_for()`
  产出前端交互 JSON。**识别覆盖从手写 ASCII 扩展到 KaTeX/LaTeX 混排题面**。
- 修死 bug：**1a** 展开式圆 `float("4x")` 必失败（系数解析重写，配方正确出圆心半径）；
  **1b** 纵向双曲线 `y²/9−x²/4=1` 被画成横向（plot_hyperbola 加 orientation，
  且 center 此前对 x 根本没生效一并修复）；**1c** Unicode 上标 x² 不匹配（归一化统一处理）；
  **1d** 统计图白底与全站割裂（7 个函数全部套 apex_style，加语义回归锁）；
  **1e** 负 z 顶点被 `max(0,…)` 截断压扁（solid_plot/_set_equal_3d 对称取值）；
  **1f** utils 空 if-pass 死代码；分段函数条件 `x<=0` 方向解析反了（附带发现）。
- 新增覆盖：顶点式圆锥曲线 `(x-h)²/a²+(y-k)²/b²=1`、分母平方 `x²/5²`、平移圆、
  负系数抛物线 `y²=-8x`、分数斜率直线、Ax+By+C=0、**多图元同轴**（圆+直线+点
  位置关系题合画一图带图例）、向量组、具名顶点三角形/四边形（复用 spec_plot 平面模式）、
  **分段函数**（LaTeX cases 环境 + "当…时"句式）、隐函数（曲线门禁）、
  **极坐标 ρ=f(θ)**（新 plot_polar，带极点/极轴标注）、**参数方程**（新 plot_parametric）、
  **正态分布 N(μ,σ²)**（μ±σ/±2σ 着色+3σ 标注）、**二项分布 B(n,p)**（茎状+期望线）、
  **含参函数 f(x)=x²-2ax+1**（静态不画避免误导，前端交互出参数滑块——高考含参
  讨论题的杀手级教具）。真实题库实测：88 题（25%）可出交互图，识别样本零错误。

### 🖼 批量场景配图归位（改点 3，影响最大的一处）

- 根因：`pick_practice_questions` 返回的 dict 缺 `has_figure` → 速练/模拟考/错题/
  复习全部吞图。新增统一出口 `attach_figure_fields()`：一次 IN 查询批量补
  `has_figure / figure_qid / figure_json` 三字段，接入速练、智能模拟卷（_sim_pick）、
  真题卷（paper_questions）、错题本（列表+优先清单）、复习队列、课程课后练习、
  变式族谱、单题卡全部链路。
- **母子题共享配图（9c）**：子题（变式）无图自动回落母题图——读取侧 serve_figure
  端点与 attach_figure_fields 双保险（figure_qid 指向真正有图的题），生成侧母题
  有图则跳过子题生成（省 AI 调用）。
- 前端 `figureBlock(q)` 统一入口：**figure_json 交互渲染 → 静态图 → 占位**三级；
  速练/模考/复习/课程用完整图，错题/族谱列表用缩略图（点击进灯箱）。
- **展示策略**（实测修正）：题库里"如图"题几乎全是立体几何（题面无方程，交互 JSON
  帮不上，继续走 AI 规格管线）；含方程的题反而不说"如图"——这类标 `optIn`，
  前端渲染为**折叠交互画板**（学生自选展开=把题面图形预载进画板，学习行为而非泄题；
  **模拟考页整体禁用**保持考试严肃性）。题卡内嵌 JSON 一律不带 keyPoints
  （零点/极值是算出来的答案）。

### 🎨 SVG/UI（改点 4/6/10）

- 配图生成两处 `save()` 补 `transparent=True`：深色底不再烤进 SVG，
  亮色主题与打印页可用（改点 4/8b）。
- 亮色主题静态图自适应（10d）：`figAdaptTheme` 8×8 像素采样分类——深底成图/
  透明底浅线自动反色滤镜，纸质扫描件（白底深字）保持原样。
- Lightbox 重写（改点 6）：Pointer Events 统一鼠标/单指拖拽、**双指捏合**、
  滚轮缩放**锚点改为光标位置**（修中心缩放漂移）、双击复位；transform-origin
  改 0 0 并按布局基点做锚点数学。
- 配图尺寸自适应（10a）：520px 固定上限 → `min(56vh, 540px)`；交互图高度随容器。
- 题库管理每题新增「⚡ 生成配图」按钮（10e）：`POST /{qid}/generate-figure`
  （管理员，auto_plot 秒回/AI 规格管线兜底，安全替换）。
- 训练舱 `cockpitBubble` 重复定义删除（后定义无 return 覆盖了前者，
  顺带修好流式气泡引用丢失的隐性 bug）。

### 📐 spec_plot 视角评分升级（改点 8c）+ 约束校验（9b）

- `_view_score` 新增两维度：共享顶点的棱投影**近共线重罚**（棱视觉合并读不出结构）、
  顶点投影**落在不相邻棱上扣分**（点压线/标签压线）；视角搜索带棱结构。
- `figure_spec.validate_spec` 新增**直角坐标约束校验**：声明的 right_angle 与
  坐标点积不符（cos∠>0.06）→ 整份规格拒收——模型标了"PA⊥AB"但坐标没解对，
  图必然是错的，宁缺毋滥。

### 🗑 死代码（改点 12）

- `api/models.py` graph_image 恒 None 字段、`index.html` .graph-img 孤儿 CSS、
  auto_plot 未用关键字正则、apex-graphics pyproject 的 plotly 可选依赖（零 import）。
- renderer 元数据硬编码 "Project Apex v5" → 跟随包版本（0.3.0）。
- 补导出：plot_spec/plot_hyperbola（一直没在 __all__）、plot_polar/plot_parametric/
  两个分布图/figure_json_for/recognize/normalize_math_text。

### ✅ 测试（改点 13）

- auto_plot 每类识别器 3+ 正例 / 2+ 反例（62 例）；语义回归锁替代脆弱的像素 golden：
  展开圆断言 center/radius、纵向双曲线断言 orientation+焦点在 y 轴、统计图断言
  figure facecolor=主题底色（等价拦截白底类 bug）、球体断言 zlim 对称。
- spec_plot 视角退化对比、负 z 不截断；figure_json keyPoints 开关、optIn 结构、
  表达式 `^` 语法；API 级整链路 8 例（生成/门禁/权限/母题回落/批量字段/抽题字段）。
- 全仓 927 通过 + 1 跳过（此前 854+1）。

## v5.9.1 — 2026-07-14 深夜 · 图像系统根治：四层根因 + 视觉质检闭环

> 详见《apex-deep-audit-20260714.md》（含 ZCode 产出审计、2026 服务器/模型选型）。

### 🐛 修复：AI 配图从未真正落盘（P0，「图还是不出」的真凶）

- `courses._generate_figure_via_spec` 里 `save` 未导入 → 每次生成在最后一步
  NameError 被吞成 warning，模型算好的规格全部白算；管理员「批量重生成」同路同死。已修。
- `POST /regenerate-figures` 并发竞态（running 标志在线程内才置位）已修：锁内先占位。

### 🐛 修复：ZCode 字体块的部署地雷

- 移除 `_backend.py` **import 时 `sys.exit(1)`**（缺字体的服务器上会让整个 Web 服务起不来）
  与库内 `logging.basicConfig` 劫持；字体解析重写为**字形级验证**四级链
  （APEX_CJK_FONT env → 随包 fonts/ 目录 → 系统候选 → 全库扫描），找不到只响亮告警。
- Dockerfile：合并冗余 apt 层，`fc-list` 文本匹配换成**构建期渲染栈自检**（真开字体文件验字形）。
- 字体回归测试重写：字形覆盖 + 渲染零缺字告警 + 阳性对照（防检测通道失效）+ SVG 文字必须为路径。
- 新增 `apex_graphics/fonts/`：随包 OFL 字体通道 + 商用授权红线说明（雅黑/SimHei 不可再分发）。

### ✨ 新增：配图视觉质检闭环 + 确定性视角优化

- `figure_spec.review_figure`：渲染后用视觉模型（glm-4v-flash 免费）对照题意审图
  （图形种类/构造点/直角标记/误导比例/视角退化），不合格把问题清单拼回提示词**带反馈重画**；
  视觉不可用自动跳过，`APEX_FIGURE_QA=0` 可关。
- `spec_plot` 视角不再写死：42 候选角确定性搜索「投影点间距最大且不拍扁」的相机位——
  修复「规格正确但三棱柱被拍成平板/顶点重影」一类退化；顶点标签改沿投影质心外推防压盖。
- 新增回归测试：斜放三棱柱选出视角的投影最小点距必须 > 展布 8%。

### 🗑 治理：存量 260 张烂图清零重做

- 全量备份至 `.apex-data/figures-legacy-20260714/`（含可回灌 SQL）后清空关联：
  实测约 85 张是同两张通用贴图复读、160 张 SVG 多为 V0-V7 错型示意图、
  十余张旧 AI 路径 PNG 带 LastResort 乱码字形（用户截图那张 = Q457）。
- 148 道「如图」题按新管线（云端规格+视觉质检，429 熔断自动降级本地）全量重做；
  出不了合格图的保持缺图并被练习池过滤，进管理员缺图清单。
- `auto_plot` 拔除统计图伪造路径（把题面数字大杂烩画成「频率分布直方图」、
  散点前半当 x 后半当 y、饼图标签全编——错图比无图害人）；stats_plot 库保留待真数据源。

### 🧹 清理：ZCode 不合格产出

- 删除 `apex-deploy/`（含教客户灌假 PPA 的 fonts-debian.yml）与虚假验证清单的字体报告；
- 5 份模板化脱节报告（PostgreSQL 部署文档/编造代码批判/GPT4All 当数学模型评星等）
  归档 `.zcode/reports-rejected-20260714/`；DEPLOY.md 字体章节重写并修步骤重号。

- 测试：854 通过 + 1 跳过全绿（净增 12 例：字体四件套/视角退化/既有全量）。改动未提交。

## v5.9 — 2026-07-14 · 商业化转身：B2B 白标三件套 + 自适应引擎大修

### 🎯 定位翻转（见《Apex 商业化定位报告》）

目标客户从「高中生 C 端」翻转为「教培机构 / 名师工作室 B2B 私有化买断」，
第二曲线为成人学历提升（专升本/成考）。本版落地第一批 B 端功能。

### ✨ 新增：白标品牌化

- `core/branding.py` + `GET/PUT /api/branding`：机构名 / 标语 / 目标考试名 / 考试日期
- GET 公开（登录页展示机构名），PUT 仅管理员；存主库 system_config（`brand:` 前缀）
- 登录页 / 侧栏 / 浏览器标题 / 倒计时 / 家长周报全局生效；设置页新增「机构品牌」卡片
- 倒计时优先级：品牌考试日期 > 用户设置年份 > 按年级自动推算高考

### ✨ 新增：邀请码注册准入

- `invite_policy/set_invite_policy`（core/auth）+ `GET/PUT /api/admin/invite`
- 开启后非首个账号注册必须提供邀请码；code 留空自动生成 6 位易传达码
- 公开端点 `GET /api/auth/register-policy` 供注册页动态显示邀请码输入框

### ✨ 新增：家长学情周报（打印页）

- `core/parent_report.py` + `GET /api/report/weekly/print[?user_id=]`
- 品牌抬头 + 本周四大指标 + 每日练习量条形 + 分模块正确率 + 纯规则小结
- 学生自查；管理员可代查任一学生（主库 ATTACH 学生库跨库统计）；零外部资源可离线打印
- 入口：报告页「🖨 打印周报」、学情看板每行「📄 周报」

### 🐛 修复：自适应引擎静默瘫痪（严重）

- 未提交的「增强版」AdaptiveEngine 在生产链路必崩（KeyError/NameError），且被
  `except: pass` 吞掉 → **BKT 掌握度从未真正更新**。已回滚到干净实现并重新接线
- BKT 按题型参数（v5.8 实现）此前从未被调用 + 题型键名不匹配（single_choice≠choice）
  双断点已修，新增别名归一；`record_answer` 现真走 `update_with_type`
- 删除 4 个伪科学增强模块（role_detector/enhanced_bkt/cognitive_scheduler/
  fsrs_cognitive_integration，~2000 行）与 2 处从未挂载的死代码
  （image_generator + api/images，~750 行，附带清除其 import 副作用目录 generated_images）
- practice.py 的自适应调用不再裸吞异常，失败记 warning 日志

### 🔬 深度优化：IRT 升级为标准 CAT 估计

- `irt.py` 重写：启发式「动态学习率」→ 累积 Fisher 信息的在线牛顿步 MAP 估计
  （θ ← θ + (y−P)/I_total，I_total = N(0,1) 先验 + Σ P(1−P)）
- 免费获得标准误 `standard_error = 1/√I_total`（能力值置信度，B 端测评报告卖点）
- 序列化含 information；旧存档按答题数估算，向后兼容

### 🐛 修复：账号与看板

- **停用账号原是安慰剂**：login/session_user 均不检查 is_active → 现新登录拒绝 +
  存量会话即时失效
- 学情看板「薄弱模块」恒为空：`conn.db_path` 属性不存在（AttributeError 被吞）→
  改为显式构造路径 + ATTACH/DETACH try/finally 防泄漏
- 「今日活跃」用 UTC 日期与本地时间戳比较（UTC+8 上午恒少算）→ 统一本地时间
- test_core.py 两例自引用 import 失败修复

### 🧪 测试

- 849 通过 + 1 跳过全绿；新增 21 例回归（IRT 牛顿步/信息量、BKT 题型别名、
  引擎全链路落库、停用账号、重置密码格式、品牌、邀请码、周报权限边界）

---

## v5.7 — 2026-07-12

### 🔄 AI 引擎翻转：API 优先 + 本地兜底

- 默认 provider 从「本地 Ollama」翻转为「API 优先」，默认供应商 `deepseek`，模型 `deepseek-v4-flash`
- 三槽位路由（strong/fast/vision）按任务类型智能分配模型
- 本地 Ollama 作为离线降级方案保留，设置页可切换「纯本地模式」
- 修复：deepseek-chat/deepseek-reasoner 2026-07-24 废弃模型名兼容

### ✨ 新增：拍照录错题（vision OCR）

- 学生拍照上传错题，API vision 模型自动 OCR 提取题目文本
- 自动入库错题本，支持手动编辑修正
- 无 API 时自动 fallback 到本地 Ollama vision 模型

### ✨ 新增：扫描 PDF 导入

- 管理员上传扫描 PDF，自动 vision fallback 进行 OCR 识别
- 规则切题优先，AI 只做补分类/纠题型

### ✨ 新增：管理员班级学情看板 + 账号管理

- 班级进度总览、学生详情、成绩分布
- 管理员账号管理（重置密码、禁用账号等）

### ✨ 新增：训练舱引导模式（苏格拉底式教学）

- AI 不直接给答案，通过逐步提问引导学生自己思考
- 苏格拉底式教学策略

### ✨ 新增：手机端体验优化

- 响应式布局适配移动端
- 触控交互优化

### 🧹 死代码清理

- workspace 从 26 → 21 成员，移除未使用的子包
- 清理未调用的端点和冗余模块

### 🐛 修复

- deepseek-chat/deepseek-reasoner 2026-07-24 废弃模型名兼容
- 「4 workers」文档矛盾，统一为单进程部署

---

## 2026-07-12 下午

### ✅ P1-1: CDN 资源本地化

**改动文件**：
- `apex_web/static/index.html`（头部 + D3 加载逻辑）

**变更**：
- KaTeX CSS/JS：从 `cdn.jsdelivr.net` → `/static/vendor/katex.min.css/.js`
- D3.js：加载镜像追加本地路径优先：`/static/vendor/d3.min.js` → jsDelivr → unpkg → cdnjs
- 下载到 `static/vendor/`：`katex.min.css` (23KB), `katex.min.js` (269KB), `auto-render.min.js` (3.4KB), `d3.min.js` (273KB)

**收益**：离线可用 + 加载更快 + 完全自主可控

---

### ✅ P1-3: 隐藏未完成端点

**改动文件**：`apex_web/api/practice.py`

- `POST /practice/self-grade` → 添加 `include_in_schema=False`（前端未调用）

**注意**：最初错误隐藏了 `courses.py` 中的笔记 API（`/notes/{note_id}/file`, `/notes/{note_id}`），但经核实这些端点被前端 `loadLessonNotes()` 和 `deleteLessonNote()` 实际调用，已回滚。

---

### ✅ P0-2: gradeSolution 骨架屏增强

**改动文件**：`apex_web/static/index.html`

**变更**（`gradeSolution()` 函数）：
- 新增分步状态指示器（4 个步骤，每步 5s 推进）
- 三点脉冲加载动画（比单纯 spinner 更直观）
- 步骤标签：定位标准答案 → 逐项核查步骤 → 评估格式 → 生成批注
- 覆盖所有退出路径（流式成功/失败/fallback）均正确清除 `stepInterval`

---

### ✅ 知识图谱 D3 已完整集成

经核实，知识图谱页面已完整接入 D3：
- `renderRelationTab()` → `_loadRelationGraph()` → `drawGraph()`
- 节点：知识 + 题目，尺寸 = 掌握度（越熟越大）
- 边：层级（灰）/ 包含（蓝）/ 依赖（绿）/ 等价（黄）
- 支持：显示/隐藏题目节点、重置缩放、悬停提示、颜色图例
- 后端：`GET /knowledge-graph/` → `apex_graph.build_combined_graph()`
- **无需额外改动** ✅

---

### 🔄 P2-1: HTML 文件按页拆分（子任务运行中）

**目标**：5508 行 `index.html` → 拆分为 `js/pages/*.js`
- `js/app.js`：全局状态 + 路由 + api()
- `js/components.js`：共享组件
- `js/pages/dashboard.js`、`practice.js`、`cockpit.js`、`mistakes.js`、`review.js`、`graph.js`、`report.js`、`settings.js`、`speed_drill.js`、`achievements.js`、`mock_exam.js`、`qbank.js`、`courses.js`

子任务 session：`agent:agent-23cbfd20:subagent:08d30d2e-c2ee-45a9-982d-34e228213c87`

---

## 已验证完整的链路

### Mock 考试全链路
```
generateExam()
  → POST /exam/generate          [exam.py:189 - build_sim_exam()]
  → renderExamBody()             [前端渲染卷面]
  → submitExam()
    → POST /exam/submit          [exam.py:211 - _earned_score()]
    → renderExamResult()         [前端渲染成绩]
  → loadExamHistory()
    → GET /exam/history          [exam.py:310]
```
✅ 链路完整，无断点。

### Cockpit 流式打字机
```
sendCockpitStream() [已在上次会话实现]
  → EventSource /api/cockpit/stream
  → SSE token 逐字显示
  → streamEnd() → 追加"继续对话"
  → S.cockpitStream 复选框开关切换
```
✅ 后端 `chat_stream()` 在 `core/cockpit.py` 已实现（Ollama/API 双支持）

### Step-check 分步校验
```
checkStep() [已在上次会话实现]
  → POST /api/practice/step-check
  → step_checker.py: check_step_equivalence()
  → 结果：equivalent/confidence/message
```
✅ 后端 `step-check` 端点已就绪

### 解答题 AI 批改
```
gradeSolution()
  → POST /api/practice/grade-solution/stream   [SSE 流式]
  → fallback: POST /api/practice/grade-solution [阻塞]
  → _renderGradeResult() → 批注渲染
```
✅ 流式 + 阻塞回退均已实现

---

## 核心架构确认

### 纯 CPU 操作（85% 流量）
判题、步骤校验、取题、Dashboard、错题本、复习计划、成就解锁、报告数据

### AI 操作（15% 流量）
训练舱聊天、解答题批改（fallback）、步骤校验（SymPy 失败后）

### 死代码清单（建议后续清理）
- `core/probability.py`：概率统计，未接入前端
- `core/geometry_graph.py`：立体几何图，`render_graph()` 未调用
- `core/prereq.py`：先修链，`/knowledge-graph/prerequisites` 已接入（实际使用）
- `core/prediction.py`：高考预测，API 已就绪（`GET /report/gaokao-prediction`）
- `core/question_graph.py`：函数图像，未接入
- `core/sample_paper.py`：样卷生成，`/exam/papers/sample`（admin 功能）
- `core/doc_import.py`：文档导入，`/questions/import/*`（admin 功能）

### 46 个未调用端点（均保留，有用时可启用）
已逐个核实，大部分是 admin 高级功能（试卷导入/生成/笔记系统/课程笔记等），
并非死代码，建议按需启用而非删除。

---

## 部署架构建议（已更新到报告）

```
用户浏览器 → Nginx (443 HTTPS) → FastAPI (Uvicorn 单进程)
                                        ↓
                        ┌───────────────┼───────────────┐
                        ↓               ↓               ↓
                   DeepSeek API     SQLite DB        静态文件
                 （默认，失败降级）  (per-user DB)     (/static/vendor/)
                        ↓ 离线降级        ↓
                   本地 Ollama      本地 Ollama（可选）
                (qwen2.5-math:7b)
```

---

## 2026-07-12 下午 · 补充完成

### ✅ P2-1: HTML 文件按页拆分（已完成）

**改动文件**：
- `apex_web/static/index.html`：5508 行 → 732 行（减少 87%）
- 新建 `apex_web/static/js/app.js`（502 行）：全局状态 + 核心工具 + 共享函数
- 新建 `apex_web/static/js/pages/`（14 个文件，4448 行总）

**拆分详情**：
| 文件 | 行数 | 内容 |
|------|------|------|
| `app.js` | 502 | S 状态、$()、api()、nav()、renderMath、showToast、whenMathReady、apiUpload、attachMathKeyboards、injectMathKbStyle、auth 逻辑 |
| `pages/dashboard.js` | 419 | render_dashboard → 概览/热力图/经验条/连胜 |
| `pages/practice.js` | 720 | render_practice → 出题/判题/分步校验/解答题批改/收藏 |
| `pages/cockpit.js` | 298 | render_cockpit → 自由问答流式/非流式/降级 |
| `pages/mistakes.js` | 163 | render_mistakes → 错题列表/筛选 |
| `pages/review.js` | 80 | render_review → FSRS 复习/Anki 主动回忆 |
| `pages/graph.js` | 405 | render_graph → 掌握树/先修路径/D3 力导向图 |
| `pages/report.js` | 160 | render_report → 成绩曲线/模块掌握/高考预测 |
| `pages/settings.js` | 356 | render_settings → 个人/服务器/外部API设置 |
| `pages/speed_drill.js` | 184 | render_speed_drill → 速练计时/统计 |
| `pages/achievements.js` | 60 | render_achievements → 成就列表 |
| `pages/mock_exam.js` | 355 | render_mock_exam → 模拟卷/真题/历史成绩 |
| `pages/qbank.js` | 463 | render_qbank → 题库管理/母题树/导入 |
| `pages/family_tree.js` | 69 | 母题家族树（qbank 子模块） |
| `pages/courses.js` | 716 | render_courses → 课程/视频/笔记/留言 |

**修复的遗漏（从 .bak 补充到 app.js）**：
- `showToast()`、`whenMathReady()`、`apiUpload()`、`attachMathKeyboards()`、`injectMathKbStyle()`

**验证**：
- ✅ 全部 15 个 JS 文件 Node.js --check 零错误
- ✅ 全部 Python 后端文件 AST 语法通过
- ✅ 所有 `render_xxx()` 函数仍被 `nav()` 可调用

### ✅ P1-2: gradeSolution 骨架屏增强（已完成）

在 `gradeSolution()` 中新增：
- 4 步分步指示器（定位标准答案 → 核查步骤 → 评估格式 → 生成批注）
- 三点脉冲动画（CSS @keyframes gradePulse）
- 步进每 5 秒推进，SSE 流式结果到达时立即清除

---

## 改动汇总

| 分类 | 项 | 状态 |
|------|-----|------|
| CDN 本地化 | KaTeX/D3 下载到 /static/vendor/ | ✅ |
| 骨架屏 | gradeSolution 分步指示器 | ✅ |
| 端点隐藏 | /practice/self-grade include_in_schema=False | ✅ |
| HTML 拆分 | index.html 5508→732 行，14 个页面模块 | ✅ |
| 知识图谱 | D3 力导向图已完整集成（无需改动） | ✅ |
| Mock 考试 | 组卷→答题→交卷→成绩 全链路完整 | ✅ |
| Cockpit 缓存 | 已有 ResponseCache，流式不缓存（正确） | ✅ |
| 课程页 | 视频/笔记/留言功能完整，空状态已就绪 | ✅ |
| 死代码清理 | 待后续进行（建议保留 admin 功能） | ⏳ P3 |
