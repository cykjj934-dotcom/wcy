---
name: apex-premium
description: Project Apex 好题典藏系统。标记好题（评分+类型）、自动识别好题、深度分析（多解对比/最优解/方法论）、典藏库筛选、好题统计、导出 Word/Markdown。当任务涉及精品题管理、好题深度分析或导出题集时使用。
---

# apex-premium

## 何时使用

- 标记/管理好题（评分、类型、收藏夹）
- 对好题做深度分析（多解、思路、变式、方法论）
- 浏览好题典藏库、统计
- 导出好题集或分析报告（Word/Markdown）

## 核心 API

| 名称 | 说明 |
|------|------|
| `PremiumManager(db).mark_premium / auto_identify / collections` | 标记/识别/收藏夹 |
| `analyze_premium(db, qid, client=None)` / `get_analysis` | 深度分析（AI+本地兜底） |
| `get_premium_library(db, filter=...)` / `get_premium_detail` | 典藏库 |
| `get_premium_stats(db)` | 统计 |
| `export_markdown / export_word / export_analysis_report` | 导出 |

## 约束

- 好题标记写 questions.is_premium；评分/类型/收藏夹/分析存于 system_config，不改 schema。
- 深度分析优先 AI（apex-deepseek），失败或无 client 时用已有解法/知识点/链接本地兜底。
- Word 导出需 python-docx；无则抛 ExportError，可改用 Markdown 导出。
