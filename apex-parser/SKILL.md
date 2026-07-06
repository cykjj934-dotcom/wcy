---
name: apex-parser
description: Project Apex AI 题目解析器。把原始题目文本解析为结构化数据（题干/答案/分类/知识点/难度/题型）、拆分解答步骤、提取考点、批量解析（带去重与进度），API 失败时本地兜底。当任务涉及导入/录入/解析数学题目文本时使用。
---

# apex-parser

## 何时使用

- 把题目文本解析为结构化题目数据
- 拆分解答过程为步骤并校验
- 提取题目考点、批量导入题库

## 核心 API

| 名称 | 说明 |
|------|------|
| `parse_question(text, client=None)` | 单题结构化解析（AI + 本地兜底） |
| `parse_solution(text, client=None)` | 解答拆步 + apex-math 校验 |
| `extract_knowledge_points(q, sol, client=None)` | 考点提取 |
| `parse_batch(texts, client, progress_callback=...)` | 批量解析（去重/并发/进度/失败隔离） |
| `validate_question(q)` | 校验 + 置信度评估 |

## 约束

- `client=None` 时走本地兜底解析，结果 `source=local`、`needs_review=True`。
- 解析结果都带 `confidence`；低于阈值或题干/答案有问题时 `needs_review=True`。
- 批量解析自动去重（按规范化题干哈希）；并发时 client 的计费已线程安全。
- 能本地判定的答案合法性用 apex-math，不额外消耗 API。
