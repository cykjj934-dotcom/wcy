---
name: apex-graph
description: Project Apex 知识图谱构建与分析。从题库构建题目/知识点/混合图谱（常数条 SQL 批量化），分析枢纽节点/知识孤岛/社区聚类/整体统计，按掌握度着色。渲染由前端 D3 负责，本包只产出 GraphData。当任务涉及知识网络构建、发现薄弱环节或分析题目关联结构时使用。
---

# apex-graph

## 何时使用

- 从题库构建题目图谱 / 知识点图谱 / 混合图谱
- 找枢纽节点、知识孤岛、知识聚类
- 图谱整体统计（节点/边/连通分量/密度）
- 用颜色直观看掌握度

## 核心 API

| 名称 | 说明 |
|------|------|
| `build_question_graph / build_knowledge_graph / build_combined_graph` | 图谱构建（GraphFilter 可筛选，筛选同时作用于题目与知识点） |
| `question_mastery / knowledge_mastery`（批量版 `question_masteries / knowledge_masteries`） | 掌握度计算（单点与批量语义一致） |
| `find_hubs / isolated_nodes` | 枢纽（加权度）/ 孤立节点 |
| `detect_communities / graph_stats` | 社区检测 / 整体统计 |
| `GraphData / Node / Edge / Community` | 数据模型（`to_networkx()` 转无向图） |
| `category_color / mastery_color` | 分类配色 / 掌握度配色 |

## 约束

- 分析基于 networkx；`GraphData.to_networkx()` 转无向图。
- 掌握度 ≥0.7 绿、≥0.4 黄、否则红；优先用 FSRS 可提取性，缺失时用正确率。
- 渲染已全部移交前端 D3，本包不含任何 HTML/Mermaid 渲染器。
