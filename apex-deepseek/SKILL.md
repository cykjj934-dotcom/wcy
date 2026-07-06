---
name: apex-deepseek
description: Project Apex 的 DeepSeek R1 教育学封装层。发起 AI 对话（苏格拉底引导/证明核查/变式生成/费曼点评/复盘）、流式与结构化输出、动态教学调控、认知锚定、成本价值监测与预算拦截。当任务需要调用 AI 做教学引导、生成内容或解析时使用。
---

# apex-deepseek

## 何时使用

- 调用 DeepSeek R1 做苏格拉底引导、证明核查、变式生成、费曼点评、复盘
- 需要流式输出、结构化（JSON）输出、自动重试
- 根据用户学习状态动态调整教学策略与提示层级
- 监测 API 成本、按价值分级控制预算

## 核心 API

| 名称 | 说明 |
|------|------|
| `DeepSeekClient.chat / chat_text / stream_chat / chat_structured` | 对话/流式/结构化 |
| `build_socratic_prompt(problem, state, anchor, level)` | 动态苏格拉底提示词 |
| `adjust_hint_level / recommend_strategy` | 教学调控 |
| `AnchorExtractor.extract(anchor, user, ai)` | 认知锚定提取 |
| `CostMonitor.dashboard()` / `classify_call` | 成本价值监测 |
| `AgentRole` | 多角色：socratic/proof_checker/variant/feynman/reviewer |

## 约束

- 必须强制使用 R1（`deepseek-reasoner`）+ 思维链；模型由 apex-config 提供。
- 所有调用经预算拦截：超支或 B 级限流时抛 `BudgetExceededError`。
- 能本地算的（apex-math）绝不调 AI；耗时调用应经 apex-jobqueue 异步执行。
- 测试用 `ScriptedTransport` 注入，离线验证，绝不发真实网络请求。
