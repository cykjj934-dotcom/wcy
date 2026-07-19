# apex-graph

Project Apex 的知识图谱构建与分析模块。把题库与知识点组织为知识网络，为前端（D3 力导向图）提供图谱数据，发现薄弱环节与知识盲区。

## 功能

- **图谱构建**：`build_question_graph`（节点=题目，大小=质量分，颜色=分类）、`build_knowledge_graph`（节点=知识点，大小=题目数，颜色=掌握度）、`build_combined_graph`（混合）。支持按分类筛选。掌握度全链路批量计算，每次构建只发起常数条 SQL。
- **分析**（networkx）：`find_hubs`（枢纽节点）、`isolated_nodes`（孤立节点）、`detect_communities`（社区检测/知识聚类）、`graph_stats`（整体统计）。
- **掌握度**：`question_mastery` / `knowledge_mastery`，基于 FSRS 可提取性（优先）与正确率；节点颜色绿/黄/红表示掌握程度。

## 快速上手

```python
from apex_graph import build_question_graph, find_hubs, detect_communities

g = build_question_graph(db)

for hub in find_hubs(g, top=3):
    print("枢纽题:", hub.label)
for c in detect_communities(g):
    print("知识聚类:", c.label, c.size)
```

## 测试

```bash
uv run pytest apex-graph/tests
```
