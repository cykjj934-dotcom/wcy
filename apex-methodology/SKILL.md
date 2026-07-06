---
name: apex-methodology
description: Project Apex 解题方法论提炼。识别解题方法（代数/几何/通用三大类）、提炼某类题方法论、多解法多维对比（速度/通用/计算量/易错）、解题思维模型、方法论卡片库。当任务涉及解题方法归纳、一题多解对比、方法论沉淀时使用。
---

# apex-methodology

## 何时使用

- 从题库提炼某类题的解题方法论（题型/方法/步骤/陷阱/技巧）
- 对一道题的多种解法做多维对比，知道何时用何法
- 识别题目用了哪些解题方法、统计方法使用频率
- 总结通用解题思维模型
- 构建/查询方法论卡片库

## 核心 API

| 名称 | 说明 |
|------|------|
| `extract_methodology(db, category=None, client=None)` | 提炼方法论（数据驱动 + AI 补充） |
| `compare_methods(db, qid, client=None)` | 多解法多维对比（≥2 解法） |
| `identify_methods(text)` / `methods_for_question(db, qid)` | 方法识别 |
| `method_frequency(db, category=None)` | 方法使用频率统计 |
| `categorize_method(name)` / `method_info(name)` | 方法归类/详情 |
| `get_thinking_models()` / `recommend_thinking_models(text)` | 解题思维模型 |
| `MethodologyLibrary(db).build_and_store/get_card/search/export_markdown` | 方法论卡片库 |

## 方法三大类

- **代数类**：换元/配方/因式分解/待定系数/分类讨论/分离参数/整体代换/放缩/裂项/错位相减/辅助角
- **几何类**：数形结合/作辅助线/坐标法/向量法/参数方程/点差法/设而不求/几何变换
- **通用类**：特殊值/排除/反证/数学归纳/构造

## 思维模型（6 种）

正向推导 · 逆向思考 · 从特殊到一般 · 从一般到特殊 · 转化与化归 · 分类与整合

## 约束

- 方法识别复用 apex-classifier 的 `extract_methods` 关键词表，补充因式分解/排除/几何变换。
- 方法对比评分本地优先，从解法的 `method_type`/`computation_load`/`difficulty` 推导；AI 仅补充推荐说明。
- 方法论卡片存 `system_config`（`methodology:card:<category>`），不改 schema；构建可经 `submit_build_job` 异步。
