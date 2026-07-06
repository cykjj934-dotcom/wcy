---
name: apex-mindmap
description: Project Apex 思维导图生成。自动生成全库/分类/月度/错题四类思维导图，导出 Mermaid/Markdown/OPML，掌握度颜色编码（🟢🟡🔴）。当任务涉及知识体系可视化、思维导图、知识盲区发现、错题分布图时使用。
---

# apex-mindmap

## 何时使用

- 可视化整个题库的知识体系
- 生成某分类/某月/错题分布的思维导图
- 导出思维导图到 Mermaid / Markdown / OPML（XMind 等）
- 用颜色一眼看出薄弱知识点

## 核心 API

| 名称 | 说明 |
|------|------|
| `MindmapGenerator(db).full()` | 全库知识体系思维导图 |
| `.category(category)` | 某分类思维导图 |
| `.monthly(year, month)` | 月度学习思维导图（新增/已掌握/薄弱/好题） |
| `.mistakes()` | 错题分布思维导图（高亮错得最多的环节） |
| `.export(mm, fmt)` / `export_mindmap(mm, fmt)` | 导出 mermaid/markdown/opml |
| `.save(mm, path)` / `save_mindmap(mm, path)` | 保存（按后缀推断格式） |
| `to_mermaid / to_markdown / to_opml` | 单独的格式渲染器 |

## 节点信息

每个节点显示：题目数量、掌握程度（颜色 🟢≥80% / 🟡60-80% / 🔴<60% / ⚪未知）、正确率；
题目叶子带 `question_id` 便于点击跳转。

## 导出格式

- **Mermaid**：`mindmap` 语法，可嵌入 Markdown
- **Markdown**：层级列表，可编辑复制
- **OPML**：标准大纲，可导入 XMind/MindManager

## 约束

- 纯本地、无 AI：结构来自 apex-db，掌握度复用 apex-graph，错题来自 apex-mistakes。
- 导出未知格式抛 `UnknownFormatError`，空导图抛 `EmptyMindmapError`。
- 全库导图每个知识点默认最多展开 12 道题目叶子，避免过大。
