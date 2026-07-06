# apex-classifier

Project Apex 的自动归类引擎。本地规则 + AI 校准的混合策略，实现零手动归类。

## 设计

- **本地规则**（离线，约 70%）：关键词 40% + 表达式特征 35%（apex-math 解析）+ 题型 15% + 复杂度 10% 的加权打分。匹配度 ≥0.8 自动归类，0.5-0.8 建议，<0.5 待分类。
- **AI 深度校准**（联网，约 95%）：DeepSeek 精确分类，校准本地错误，补充细粒度知识点。
- **混合策略**：本地先出结果（立即可用），AI 后台校准（提升准确率），用户可手动覆盖（最终以用户为准）。

## 功能

- **分类** `classify`：一/二级分类 + 难度 + 置信度 + 状态（auto/suggest/pending）。
- **知识点提取** `extract_knowledge_points`：核心/次要考点。
- **自动打标签** `generate_tags` / `apply_tags`：知识点/方法/质量标签。
- **自动发现关联** `auto_link` / `discover_links`：基于 apex-links 推荐并建链。
- **质量评估** `assess_quality`：好题/经典题/易错题/母题/陷阱题 + 质量分。
- **批量归类** `batch_classify`：只归类未分类的，进度回调，可一键写回。

## 快速上手

```python
from apex_classifier import classify, auto_classify_one, batch_classify

r = classify("求函数 f(x)=x^3 的导数并讨论单调性")   # 本地分类
print(r.category, r.confidence, r.status.value)

full = auto_classify_one("...", client)             # 分类+知识点+方法+质量+标签
items = batch_classify(db, client=client, apply=True,
                       progress_callback=lambda p, t: print(p, t))
```

## 测试

```bash
uv run pytest apex-classifier/tests
```
