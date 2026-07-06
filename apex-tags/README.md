# apex-tags

Project Apex 的标签体系。自由标签 + 系统标签 + 智能标签，灵活组织与快速筛选题目。

## 功能

- **标签管理** `TagManager`：CRUD、关联、统计、批量操作。系统标签不可删/改名。
- **三类标签**：
  - **自由标签**：用户自定义。
  - **系统标签**：内置 12 个（经典题/易错题/好题/母题/陷阱题、高考真题/模拟题/竞赛题、选择/填空/解答/证明题）。
  - **智能标签**：动态计算（最近7天做错、即将遗忘(FSRS)、高频考点、薄弱知识点）。
- **筛选与搜索** `filter_by_tags`（多标签 AND/OR）、`search_tags`（模糊）、`tag_cloud`（按频率）、`tag_usage_stats`。

## 快速上手

```python
from apex_tags import TagManager, generate_smart_tags, filter_by_tags

mgr = TagManager(db)
mgr.seed_system_tags()                       # 初始化系统标签
t = mgr.create_tag("导数专题", color="#277DA1")
mgr.add_tag_to_question(question_id=1, tag_id=t.id)
print(mgr.get_tag_stats(t.id))               # 题目数、正确率、平均难度

# 多标签筛选
qs = filter_by_tags(db, [t.id], mode="AND")

# 智能标签（不落库，动态计算）
for st in generate_smart_tags(db):
    print(st.name, st.count, st.question_ids)
```

## 测试

```bash
uv run pytest apex-tags/tests
```
