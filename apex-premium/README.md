# apex-premium

Project Apex 的好题典藏系统。精品题目深度分析，沉淀高质量题目资源。

## 功能

- **好题标记** `PremiumManager`：五星评分 + 类型（经典/母题/技巧/陷阱/综合/压轴）、按质量分自动识别、收藏夹。
- **深度分析** `analyze_premium`：AI 深度分析（背景、核心考点、多解对比、最优解、思路、常见错误、变式、方法论）+ 本地兜底；结构化存储。
- **典藏库** `get_premium_library` / `get_premium_detail`：按类型/分类/难度/评分/收藏夹筛选分页。
- **统计** `get_premium_stats`：好题总数、各类型/分类、新增、已分析数、平均评分。
- **导出** `export_markdown` / `export_word`：好题集、深度分析报告（Word 用 python-docx）。

## 快速上手

```python
from apex_premium import PremiumManager, PremiumType, analyze_premium, get_premium_library, export_word

mgr = PremiumManager(db)
mgr.mark_premium(1, rating=5, premium_type=PremiumType.CLASSIC)
mgr.auto_identify(threshold=0.7)              # 按质量分自动识别好题

analysis = analyze_premium(db, 1, client)     # AI 深度分析（无 client 则本地兜底）
lib = get_premium_library(db, page=1)
export_word(db, [e.question_id for e in lib], "好题集.docx")
```

## 测试

```bash
uv run pytest apex-premium/tests
```
