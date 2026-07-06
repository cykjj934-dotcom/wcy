---
name: apex-socrates
description: Project Apex 动态脚手架引导导师。苏格拉底式引导（不直接给答案）、错误类型动态识别、5 级提示卡壳兜底（最多 6 轮）、卡壳题自动入错题本、认知锚定多轮连贯。当任务涉及引导式解题、错误诊断引导、苏格拉底提问时使用。
---

# apex-socrates

## 何时使用

- 引导学生自己想出答案（而非直接给答案）
- 根据学生的错误类型动态调整引导深度
- 多轮引导 + 卡壳兜底（5 级提示，第 6 次给答案并入错题本）
- 需要识别学生错误类型（计算/公式/概念/方法/没思路）

## 核心 API

| 名称 | 说明 |
|------|------|
| `SocraticTutor(db, client=None)` | 导师入口；client=None 时本地兜底 |
| `.begin(problem)` / `.begin_from_question(qid)` | 开启引导会话 |
| `.respond(session, user_answer, user_steps=None)` | 处理一次作答 → `TutorResponse` |
| `analyze_error_type(problem, ans, steps, sol, client=None)` | 错误类型识别 |
| `decide_scaffold(analysis, wrong_count=...)` | 脚手架决策 |
| `build_hint(level, problem, analysis, anchor, client=None)` | 生成提示 |
| `DialogManager` | 状态机底层 |

## 错误类型 → 引导策略

| 错误类型 | 引导策略 |
|---------|---------|
| 单纯计算失误 | 轻微提示，指出哪步可能算错 |
| 公式记忆错误 | 提示公式正确形式 |
| 核心概念混淆 | 降低门槛，给反例/类比 |
| 方法选择不当 | 引导换思路 |
| 完全没思路 | 从最基础搭脚手架 |

## 卡壳兜底阶梯（层级越大越具体）

第1错→L1 方向 · 第2错→L2 方法 · 第3错→L3 步骤 · 第4错→L4 关键 ·
第5错→L5 完整思路（不给答案）· 第6错→L6 完整答案 +「卡壳题」入错题本优先复习。

## 约束

- 永远不直接给答案（仅 L6 兜底给）；做对升级、做错降级。
- 错误识别本地优先：`check_steps` 定位 + `check_equivalence` 判对错 + `diagnose` 分类；本地无法判定且有 client 时才 AI 语义分析。
- 卡壳题写入 `attempts`（is_correct=False）+ `MistakeStore` 类型覆盖 + `system_config` 的 `socratic:stuck:<qid>` 标记，不改 schema。
- 每轮自动更新 `CognitiveAnchor`（apex-deepseek）以保持多轮连贯。
- UI 用 `st.fragment` 局部刷新；纯函数 `typewriter_chunks/format_*_markdown` 可离线单测。
