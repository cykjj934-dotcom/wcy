---
name: apex-graph
description: Project Apex 知识图谱可视化。从题库构建题目/知识点图谱、渲染为 Mermaid 或交互式 HTML、分析枢纽题/知识孤岛/最短路径/中心性/社区聚类、按掌握度着色。当任务涉及可视化知识网络、发现薄弱环节或分析题目关联结构时使用。
---

# apex-graph

## 何时使用

- 把题库/知识点可视化为图谱
- 找枢纽题、知识孤岛、知识聚类
- 计算两题最短路径、节点中心性
- 用颜色直观看掌握度

## 核心 API

| 名称 | 说明 |
|------|------|
| `build_question_graph / build_knowledge_graph / build_combined_graph` | 图谱构建（可筛选） |
| `to_mermaid / to_mindmap` | Mermaid 渲染 |
| `to_html / save_html` | 交互式 HTML（vis-network，无需 pyvis） |
| `find_hubs / find_islands / find_shortest_path` | 枢纽/孤岛/路径 |
| `calculate_centrality / detect_communities / graph_stats` | 中心性/社区/统计 |

## 约束

- 分析基于 networkx；`GraphData.to_networkx()` 转无向图。
- 掌握度 ≥0.7 绿、≥0.4 黄、否则红；优先用 FSRS 可提取性，缺失时用正确率。
- 交互式渲染默认内置 vis-network HTML，断网仅缺 CDN 脚本；装了 pyvis 可用 `to_pyvis_network`。
