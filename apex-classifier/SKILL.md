---
name: apex-classifier
description: Project Apex 自动归类引擎。自动给题目分类（一/二级分类+难度+置信度）、提取知识点、生成并应用标签、发现并建立关联、评估题目质量、批量归类。本地规则离线快速 + AI 深度校准。当任务涉及自动整理题库、分类打标签或质量评估时使用。
---

# apex-classifier

## 何时使用

- 自动判断题目分类、难度、知识点
- 自动给题目打标签、发现关联题
- 评估题目质量（好题/易错题/经典题等）
- 批量整理导入的题目

## 核心 API

| 名称 | 说明 |
|------|------|
| `classify(text, client=None)` | 混合分类（本地 + AI 校准） |
| `classify_local / classify_with_ai` | 纯本地 / 纯 AI |
| `extract_knowledge_points / extract_methods` | 知识点 / 方法提取 |
| `generate_tags / apply_tags` | 标签建议 / 落库 |
| `discover_links / auto_link` | 关联发现 / 自动建链 |
| `assess_quality` | 质量评估 |
| `auto_classify_one / batch_classify` | 单题/批量全套归类 |

## 约束

- 置信度 ≥0.8 自动归类、0.5-0.8 建议、<0.5 待分类；本地约 70%、AI 校准约 95%。
- 批量默认只处理未分类题（`only_unclassified=True`），避免重复浪费。
- AI 失败自动回退本地结果；用户手动修正优先级最高。
