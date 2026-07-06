---
name: apex-feynman
description: Project Apex 两轮互动式费曼答辩模块。用户用通俗语言讲题，AI 五维评分（准确性/完整性/清晰度/简洁性/深度理解）并针对逻辑漏洞发起追问（边界/反例/推广/本质/细节），梯度 XP 奖励。当任务涉及费曼输出检验、讲题答辩、以教促学时使用。
---

# apex-feynman

## 何时使用

- 让学生「讲出来」检验是否真懂（费曼学习法）
- 对讲解做五维评分并给结构化反馈
- 针对讲解漏洞发起追问（两轮答辩）
- 追踪费曼得分趋势、薄弱维度、累计 XP

## 核心 API

| 名称 | 说明 |
|------|------|
| `InteractiveViva(db, client=None)` | 答辩入口；client=None 时本地兜底 |
| `.start(problem)` / `.begin_from_question(qid)` | 开启答辩 |
| `.submit_explanation(session, text)` | 第 1 轮 → 返回追问 |
| `.submit_probe_answers(session, answers)` | 第 2 轮 → 返回 `FeynmanFeedback` |
| `.run_full(problem, explanation, answers)` | 一次跑完两轮 |
| `.submit_evaluation_job(...)` | 经 apex-jobqueue 异步评估 |
| `score_explanation / local_score / ai_score` | 五维评分 |
| `generate_probes(problem, text, client=None)` | 追问生成 |
| `build_feedback / render_feedback_markdown` | 结构化反馈 |
| `FeynmanRecorder(db)` | 记录/趋势/雷达/薄弱维度/XP |

## 五维评分（各 20，总 100）

准确性 · 完整性 · 清晰度 · 简洁性 · 深度理解

## 等级与奖励

| 分数 | 等级 | 称号 | XP× | 成就 |
|------|------|------|-----|------|
| 90-100 | 费曼大师 | 费曼大师 | ×3.0 | 🏆 |
| 75-89 | 理解良好 | 小讲师 | ×2.0 | ⭐ |
| 60-74 | 初步理解 | 讲解新手 | ×1.0 | ✅ |
| 40-59 | 理解不足 | 需要加油 | ×0.5 | 💪 |
| 0-39 | 完全没懂 | 还没理解 | ×0.1 | 📚 |

## 约束

- 两轮互动：先讲解→AI 追问→再答→综合评分，比单向打分更能检验真懂。
- 评分本地优先：`local_score` 透明启发式（知识点覆盖/逻辑连接词/深度词/口水词）；有 client 时 AI 评分，失败回退本地。
- 费曼 XP = 基础 XP × 等级倍率（区别于 apex-xp 的固定 feynman 加成）。
- 记录存 `system_config` 的 `feynman:records`（JSON 列表），不改 schema。
- 语音识别不内置，需注入 `Transcriber`；提纲/公式工具为纯函数可离线用。
