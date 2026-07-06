# apex-methodology

Project Apex 第7批 · 模块 29 —— **解题方法论提炼**。

从大量题目中提炼解题方法论，总结通用解题思路，从「刷一道题」到「掌握一类题」。

## 功能

- **方法识别**：自动识别题目用了哪些方法（代数/几何/通用三大类），统计使用频率
- **方法论提炼**：提炼某类题的常见题型、常用方法、一般步骤、常见陷阱、典型例题、优化技巧
- **方法对比**：同一题多种解法的速度/通用性/计算量/易错程度多维对比
- **思维模型**：6 种通用解题思维模型 + 按题面特征推荐
- **方法论库**：卡片化组织、搜索、导出

## 快速上手

```python
from apex_methodology import extract_methodology, compare_methods, MethodologyLibrary

m = extract_methodology(db, "函数", client=client)   # client 可为 None
print(m.problem_types, [mu.name for mu in m.methods])

cmp = compare_methods(db, question_id)               # 需要 ≥2 种解法
print(cmp.fastest, cmp.recommendation)

lib = MethodologyLibrary(db, client=client)
card = lib.build_and_store("数列")
print(lib.export_markdown(card))
```

## 模块结构

| 文件 | 职责 |
|------|------|
| `methods.py` | 方法目录 + 识别 + 频率统计 |
| `extractor.py` | 方法论提炼（本地 + AI） |
| `comparison.py` | 多解法多维对比 |
| `thinking.py` | 6 种解题思维模型 |
| `library.py` | 方法论卡片库 |
| `models.py` | 数据模型与枚举 |

## 测试

```bash
uv run pytest apex-methodology/tests
```
