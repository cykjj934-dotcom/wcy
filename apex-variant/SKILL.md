---
name: apex-variant
description: Project Apex 高质量变式题多重审核引擎。针对用户错因靶向生成考点同源、场景异构的变式题（举一反三），三重审核闭环（出题人→SymPy 求解→打磨官）+ 数学等价去重 + 质量分级。当任务涉及变式题生成、举一反三练习、错因靶向出题时使用。
---

# apex-variant

## 何时使用

- 根据用户的具体错因，靶向生成「练一道顶三道」的变式题
- 对一道母题批量生成同考点、异场景的变式
- 需要对变式题做去重（避免换汤不换药）与质量分级
- 浏览/推荐某知识点下的变式题

## 核心 API

| 名称 | 说明 |
|------|------|
| `VariantGenerator(db, client=None, solver=None)` | 引擎入口；client=None 时全程本地兜底 |
| `.generate_variants(qid, error_type=..., count=3)` | 错因分析→三重闭环→去重→分级→入库 |
| `.get_variants(qid)` / `.get_variant_meta(vid)` | 变式题库查询 |
| `.recommend_variants(knowledge_point=..., limit=5)` | 按薄弱点推荐 |
| `.submit_generation_job(qid, ...)` | 经 apex-jobqueue 异步生成，返回 job_id |
| `analyze_error_cause(content, error_type=...)` | 错因→靶向变式类型 |
| `MultiAgentPipeline(client=..., solver=...)` | 三重审核闭环（generate/verify/polish/run） |
| `check_variant_quality(original, variant, vtype)` | 质量评估（相似度/结构/难度/等级） |
| `is_duplicate / similarity_score / dedup_candidates` | 数学等价去重 |

## 错因→变式策略

| 错因 | 变式类型 | 手段 |
|------|---------|------|
| 公式记错 | FORMULA_SCENE | 换公式应用场景 |
| 定义域遗漏 | DOMAIN_TRAP | 换定义域陷阱载体（分母/根号/对数） |
| 分类讨论不全 | CLASSIFICATION_DIM | 增加分类维度 |
| 计算错误 | COMPUTE_COMPLEXITY | 提升系数复杂度 |
| 概念混淆 | CONCEPT_ANGLE | 换考察角度 |
| 方法选择不当 | METHOD_SWITCH | 引导改用最优解法 |

## 质量分级（相似度越低越好）

- 优秀 0.3–0.5：考点相同，形式差异大
- 良好 0.5–0.7：可接受
- 差 >0.7：换汤不换药，丢弃

## 约束

- 三重闭环：R1 出题人 → SymPy 求解验证 → R1 打磨官；不通过则重生（默认 ≤2 轮）。
- 能本地算的绝不调 AI：`SymPySolver` 本地求解验证；无 client 时出题/打磨退化为本地策略。
- 变式入库为 `questions.source='variant'` + `parent_id`；变式元数据存 `system_config`（`variant:meta:<id>`），不改 schema。
- 所有 AI 生成可经 `submit_generation_job` 异步执行。
