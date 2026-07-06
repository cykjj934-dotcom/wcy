# apex-socrates

Project Apex 第6批 · 模块 26 —— **动态脚手架引导导师**。

基于动态脚手架教学技术的苏格拉底式引导导师。摒弃固定档位提示，根据用户的**具体
错误类型**动态调整引导策略，最大化主动回忆与生成学习效应。

## 设计原则

- **不直接给答案**：永远引导用户自己想出来（仅第 6 次兜底给答案）
- **动态脚手架**：按错误类型调整提示深度
- **保护积极性**：卡壳了降级引导，做对了升级挑战
- **生成效应**：让用户主动生成答案

## 卡壳兜底（确保不死循环）

| 第 N 次错 | 提示层级 | 内容 |
|----------|---------|------|
| 1 | L1 方向提示 | 从哪入手 |
| 2 | L2 方法提示 | 用什么方法 |
| 3 | L3 步骤提示 | 关键第一步 |
| 4 | L4 关键提示 | 点破难点 |
| 5 | L5 完整思路 | 完整思路（**不给答案**） |
| 6 | L6 完整答案 | 答案+解析，标记卡壳题入错题本 |

## 快速上手

```python
from apex_socrates import SocraticTutor
from apex_deepseek import Problem

tutor = SocraticTutor(db, client=client)        # client 可为 None → 本地兜底
session = tutor.begin(Problem(content="求 y=log2(x^2-2x-3) 的定义域", answer="(-inf,-1)U(3,+inf)"))

resp = tutor.respond(session, user_answer="x^2-2x-3>=0")
print(resp.state.value, "|", resp.message)       # 引导中 | 💡 方向提示...
```

连续答错会逐级加深提示，第 6 次给出完整答案并把该题加入错题本（优先复习）。

## 模块结构

| 文件 | 职责 |
|------|------|
| `tutor.py` | 对外入口 SocraticTutor |
| `dialog_manager.py` | 对话状态机 + 卡壳兜底 + 错题本 + 锚定 |
| `error_analyzer.py` | 错误类型识别（SymPy + AI 兜底） |
| `scaffolding.py` | 动态脚手架决策 |
| `hint_levels.py` | 5+1 级提示阶梯与提示生成 |
| `ui_components.py` | Streamlit 局部刷新组件 + 纯函数 |
| `models.py` | 数据模型与枚举 |

## 测试

```bash
uv run pytest apex-socrates/tests
```
