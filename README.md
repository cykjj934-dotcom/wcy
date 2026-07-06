# Project Apex v5 — 深度学习知识引擎

**整合版：38 个业务模块 + 全新 Web UI + DeepSeek / Ollama 双后端**

一个 uv workspace，基于 Project Apex 所有历史版本的优点整合而成。

## 版本特性

| 特性 | v1 | v2 | v3/v4 | **v5** |
|------|:--:|:--:|:-----:|:------:|
| 业务模块数 | 34 | 39 | 38 | **38** |
| Web UI | Streamlit | FastAPI+SPA | Streamlit | **FastAPI+SPA** |
| 深色/浅色自适应 | ❌ | ✅ | ❌ | ✅ |
| AI 后端 | DeepSeek | DeepSeek+Ollama | DeepSeek+Ollama | **DeepSeek+Ollama** |
| 一键启动 | ✅ | ✅ | ✅ | **✅** |
| 离线可用 | ✅ | ✅ | ✅ | ✅ |
| 数学公式渲染 | ❌ | ❌ | ❌ | **✅ MathJax** |
| AI 训练舱 | 需 Key | 本地优先 | 需 Key | **本地优先** |
| 间隔复习 | FSRS v5 | FSRS v5 | FSRS v5 | **FSRS v5** |
| 出错本+错因分析 | ✅ | ✅ | ✅ | ✅ |

## 38 个业务模块（8 批全部完成）

### 第1批 — 基础设施
- **apex-config** — 配置管理（单例、热更新、API Key 加密、成本追踪）
- **apex-logger** — 日志系统（分级、轮转、性能计时、审计）
- **apex-crypto** — 加密工具（AES-256-GCM 字段加密、设备密钥派生）
- **apex-db** — 数据库层（SQLite+WAL、CRUD、迁移、事务）
- **apex-backup** — 自动备份与恢复
- **apex-seed** — 种子数据（105知识点、45经典题、系统标签、成就）
- **apex-jobqueue** — 异步任务队列

### 第2批 — 数学引擎 + AI
- **apex-math** — 数学判定引擎（SymPy 多维同构校验）
- **apex-deepseek** — DeepSeek 教育学封装
- **apex-parser** — AI 题目解析器
- **apex-graphics** — 数学图形渲染（matplotlib+SymPy）

### 第3批 — 知识网络
- **apex-links** — 双向链接系统
- **apex-graph** — 知识图谱可视化（networkx）
- **apex-tags** — 标签体系
- **apex-classifier** — 自动归类引擎

### 第4批 — FSRS 记忆引擎 + 游戏化
- **apex-fsrs** — FSRS v5 记忆算法
- **apex-review-scheduler** — 复习调度器
- **apex-xp** — 经验值与等级系统
- **apex-streak** — 连胜机制
- **apex-achievements** — 成就系统（32个成就）

### 第5批 — 题库管理
- **apex-library** — 题库业务层
- **apex-mistakes** — 错题本系统
- **apex-premium** — 好题典藏
- **apex-import** — 文档导入（Word/Markdown）

### 第6批 — 变式 + 苏格拉底 + 费曼
- **apex-variant** — 变式题多重审核引擎
- **apex-socrates** — 苏格拉底引导导师
- **apex-feynman** — 费曼答辩

### 第7批 — 复盘总结
- **apex-review-engine** — 复盘引擎
- **apex-methodology** — 解题方法论
- **apex-mindmap** — 思维导图

### 第8批 — UI + 集成
- **apex-web** — FastAPI + SPA Web UI（全新 v5 界面）
- **apex-io** — 多格式导入导出
- **apex-backup-ui** — 备份恢复 UI
- **apex-main** — 主入口与集成

### v2 新增（已整合）
- **apex-math-formula** — 数学公式处理
- **apex-adaptive** — 自适应学习
- **apex-ollama** — 本地 Ollama 模型
- **apex-scraper** — 题目爬取

## 一键启动

**双击 `启动Apex.command`** → 浏览器自动打开 http://localhost:7860

### 或命令行启动

```bash
cd /Users/burger/Desktop/软件工程5
uv sync                    # 安装依赖（仅首次）
uv run python -m apex_web  # 启动服务
```

### 自定义端口

```bash
APEX_PORT=8080 uv run python -m apex_web
```

## 界面预览

- 🏠 **今天学什么** — 行动中枢：最薄弱模块 TOP5、高频错题、今日待复习
- ✏️ **练题** — 随机/错题强化/每日推荐，多策略判题
- 🤖 **AI 训练舱** — AI 命题 + 苏格拉底引导 + 多轮对话
- ❌ **错题本** — 自动归集 + 错误类型分析 + 知识漏洞溯源
- 📈 **间隔复习** — FSRS v5 调度，四级评分
- ⚙️ **设置** — API Key、模型配置、学习偏好

## 技术栈

- **后端**：Python 3.12+ / FastAPI / uvicorn
- **前端**：原生 JS 单文件 SPA / MathJax 公式渲染
- **AI**：DeepSeek V4-Pro（线上）/ Ollama（本地 qwen2.5:7b / deepseek-r1:7b）
- **数学**：SymPy / matplotlib / networkx
- **数据**：SQLite + WAL / FSRS v5
- **包管理**：uv workspace（38 个可独立 import 的模块）

## 开发约定

- Python 3.12+，全量类型注解
- 自定义异常类，禁止裸 `raise Exception`
- 单元测试覆盖率 ≥ 85%
- 所有用户数据在 `~/.apex/` 下
- 所有耗时操作通过 apex-jobqueue 异步执行
- 所有数据库写入使用事务

## 对比旧版

| 旧版 | 状态 |
|------|------|
| 软件工程1 | 原始 Streamlit 版，34模块，仅 DeepSeek |
| 软件工程2 | 重构版，FastAPI 深色 UI，有 Git 仓库 |
| 软件工程3 | 回退 Streamlit，38模块但 UI 倒退 |
| 软件工程4 | v3 去 Git 清理版 |

**v5 = v2 的现代 UI + v4 的完整模块 + 参考 UI 的干净设计 + MathJax 公式支持**
