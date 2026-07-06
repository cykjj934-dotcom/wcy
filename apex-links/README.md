# apex-links

Project Apex 的双向链接系统。类似 Obsidian/RemNote，让题目从孤立的点变成互相关联的网络。

## 功能

- **链接管理** `LinkManager`：增删改查链接，7 种链接类型（变式/同考点/解法相似/进阶/基础/对比/母题-子题）。
- **反向链接自动维护**：A→B 一条记录即可从两端可见；查 `direction="incoming"` 就是反向链接；有方向语义的类型（进阶↔基础）反向展示时自动翻转。
- **链接强度计算** `compute_strength`：知识点重合度(0.4) + 解法相似度(0.3) + 分类相似度(0.2) + 难度接近度(0.1)。
- **关联推荐** `suggest_links`：基于知识点/解法/分类自动推荐关联题，按强度排序，一键确认。

## 快速上手

```python
from apex_links import LinkManager, suggest_links, confirm_suggestion

mgr = LinkManager(db)
mgr.add_link(1, 2, "变式", strength=0.8, description="参数变化")

# 反向链接（题2看到题1指向它）
for v in mgr.get_links(2, direction="incoming"):
    print(v.other_id, v.link_type, v.strength)

# 自动推荐关联题
for s in suggest_links(db, 1, limit=5):
    print(s.to_question_id, s.link_type, s.strength, s.reason)
    confirm_suggestion(db, s)   # 一键确认
```

## 测试

```bash
uv run pytest apex-links/tests
```
