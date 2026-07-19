# Project Apex v5 — 数学智能教学系统（机构白标版）

**21 个业务模块 · FastAPI + 原生 JS 单页 UI · API 优先 + 本地 Ollama 兜底**

一个 uv workspace 单体仓库。产品双板块：**刷题训练**（题库/考试/错题/复习全闭环）
+ **自建视频课程**（管理员上传视频、配课后题）。多账号体系（首位注册者为管理员）。

**面向 B 端私有化交付**：机构白标（机构名/标语/目标考试全局换肤）、邀请码注册准入、
带机构品牌的家长学情周报——一次买断部署在机构自己的机器上，学员数据不出门，
本地模型 AI 用量零边际成本。默认皮肤仍为高中数学高考版。

AI 引擎采用 **CPU + API 混合架构**（两阶段）：
- **前期（当前）**：不急、质量不敏感的日常任务走本地 Ollama（CPU，零成本），
  必须高质量的压轴判题/证明/出题走云端 API。
- **后期（用户增长）**：上 GPU 部署大模型服务，减少 API 依赖。
详见 [AI_GPU_SCALE_PLAN.md](AI_GPU_SCALE_PLAN.md)。

## AI 使用原则（本项目的架构底线）

> **能不用模型就不用；用模型的场景就把价值榨干。**

| 场景 | 引擎 | 为什么 |
|------|------|--------|
| 填空题判分 | SymPy 代数等价 + 规则归一化 | 数学对错是精确问题，模型又慢又会瞎判 |
| 选择题判分 | 字母集合比较（多选按高考规则部分分） | 无需任何智能 |
| **解答题批改** | **API LLM 按步骤给分（0-100 + 分步点评），离线走本地 Ollama** | 过程判分只有模型能做——API 高质量，CPU 本地免费兜底 |
| AI 现场出题 | 本地 Ollama 先出 + API 兜底 + 联网素材 + 查重入库 | 不急的场景 CPU 先跑，省 API 钱 |
| 错因讲解/反例 | 本地 Ollama 优先，API 兜底（异步，不阻塞判题） | 省 API 费，离线可用 |
| 文档导入增强 | 规则切题优先，API vision 做 OCR/补分类/纠题型 | 规则能干的不劳模型 |
| 周/月复盘、分数预测、学习画像 | 纯统计模板 | 数据汇总要确定性和瞬时，模型只会添乱 |
| 变式题、提示阶梯、先修链 | 本地规则/模板 + API 辅助 | 同上 |

## 模块清单（21 个）

**基础设施**：apex-config / apex-logger / apex-db / apex-seed

**数学与 AI 引擎**：apex-math（SymPy 判定）/ apex-math-formula（LaTeX 规范化）/
apex-graphics（函数/几何/立体绘图 + 保守版题图自动生成）/ cockpit（AI 路由引擎，CPU Ollama + API 混合架构）

**知识网络**：apex-graph

**记忆与游戏化**：apex-fsrs（FSRS v5）/ apex-review-scheduler / apex-xp / apex-achievements

**题库与学习闭环**：apex-mistakes / apex-import（文档导入）/
apex-variant（本地变式）/ apex-review-engine（周月复盘，纯统计）/ apex-adaptive（自适应难度）

**应用层**：apex-main（初始化/集成）/ apex-web（全部 API + 单文件 SPA + 内置 Ollama 客户端）

## 一键启动

**双击 `启动Apex.command`** → 浏览器自动打开 http://localhost:7860

```bash
uv sync                    # 安装依赖（仅首次）
uv run python -m apex_web  # 启动服务（端口被占自动 +1）
uv run pytest              # 全量测试
```

部署到云服务器（含 **¥188/年轻量机 + API 主推方案**、离线部署附录、Nginx/HTTPS、cron 备份）
见 [DEPLOY.md](DEPLOY.md)。

## 功能地图（13 页）

- 🏠 **今日学习** — 高考倒计时 + 今日计划（到期复习/错题重练/薄弱专项/新题保量）+ 周进步
- 📚 **我的课程** — 视频上传/播放（倍速/断点续播/Range 流）+ 课后题 + 留言 + 课堂笔记
- ✏️ **练题** — 四种题型；填空 SymPy 判分、选择字母判分、**解答题 AI 分步批改（新）**；收藏/提示/变式/分步解析
- 🤖 **AI 训练舱** — API/本地模型出题/判题/追问，SymPy 最终裁决；**引导模式（苏格拉底式教学）**
- ⚡ **速练** — 限时三模块连刷
- 📄 **考试中心** — 新高考结构智能组卷 + 真题档案 + **历史成绩单（新）**
- ❌ **错题本** — FSRS 重练排程 + **AI 讲错因** + 手动录错题 + **拍照录错题（vision OCR）** + 打印导出
- 📈 **复习** — FSRS 四档评分，间隔透明；**先回忆再看答案（新，对标 Anki）**
- 🧭 **知识图谱** — 掌握度清单 + 先修链学习路径 + 一键"练这个模块"（没题时 AI 现场出）
- 📊 **学习报告** — 周/月复盘 + 高考分数预测（纯统计）+ 三项事实学习画像
- 🏆 **成就** — 35 个成就进度
- 🗂 **题库管理**（管理员）— 题目编辑器/组卷/试卷 JSON 导入/文档解析导入/**扫描 PDF 导入**/缺图题清单/来源筛选
- 📊 **学情看板**（管理员）— 班级进度总览/学生详情/账号管理（停用即时生效）/**每生一键家长周报（新）**
- ⚙️ **设置** — 学习进度（年级出题过滤）/高考年份/**机构品牌白标（新）**/**邀请码注册准入（新）**/API Key 配置/AI 引擎健康面板
- 🖨 **家长周报**（新）— 品牌抬头 + 每日练习量 + 分模块正确率 + 自动小结，打印/存 PDF 发家长群

## 技术栈

- **后端** Python 3.12+ / FastAPI / uvicorn（单进程，SQLite + 进程内缓存）
- **前端** 原生 JS 单文件 SPA（`apex-web/apex_web/static/index.html`，无构建步骤）/ KaTeX
- **AI** API 优先（DeepSeek/智谱/百炼）+ 本地 Ollama 兜底；三槽位路由（strong/fast/vision）
- **数学** SymPy / matplotlib / networkx
- **数据** SQLite + WAL；主库（共享内容）+ 每学生独立库 ATTACH，零改动数据隔离
- **包管理** uv workspace

## 开发约定

- Python 3.12+，全量类型注解；自定义异常，禁止裸 `raise Exception`
- 改动必须跑全量 `uv run pytest`（约 1000 用例）
- 改静态文件/代码后必须重启正在运行的服务实例（`_load_html` 有缓存）
- `questions.difficulty` 是 0.0-1.0 连续浮点；星级换算走 `core/practice._difficulty_stars`
- apex-db 的 `Database` 自动提交、**没有 `db.commit()`**；多语句原子操作用
  `with db.transaction() as conn` 且块内必须用 `conn`
- 公式渲染统一 `renderMath()`（KaTeX 手动扫描），不要引入 auto-render
