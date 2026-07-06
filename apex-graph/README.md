# apex-graph

Project Apex 的知识图谱可视化模块。把题库与知识点可视化为知识网络，发现薄弱环节与知识盲区。

## 功能

- **图谱构建**：`build_question_graph`（节点=题目，大小=质量分，颜色=分类）、`build_knowledge_graph`（节点=知识点，大小=题目数，颜色=掌握度）、`build_combined_graph`（混合）。支持按分类/难度/标签筛选。
- **渲染**：`to_mermaid` / `to_mindmap`（嵌入 Markdown）、`to_html`（自包含 vis-network 交互式图谱：拖拽/缩放/悬停/力导向，无需 pyvis）。
- **分析**（networkx）：`find_hubs`（枢纽题）、`find_islands`（知识孤岛）、`find_shortest_path`（两题最短路径）、`calculate_centrality`（中心性）、`detect_communities`（社区检测/知识聚类）。
- **掌握度着色**：节点颜色绿/黄/红表示掌握程度，基于 FSRS 可提取性与正确率。

## 快速上手

```python
from apex_graph import build_question_graph, to_mermaid, to_html, find_hubs, detect_communities

g = build_question_graph(db)
print(to_mermaid(g, direction="LR"))     # Mermaid 源码
html = to_html(g)                        # 交互式 HTML

for hub in find_hubs(g, top=3):
    print("枢纽题:", hub.label)
for c in detect_communities(g):
    print("知识聚类:", c.label, c.size)
```

## 测试

```bash
uv run pytest apex-graph/tests
```
