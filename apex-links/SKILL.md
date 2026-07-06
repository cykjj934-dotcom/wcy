---
name: apex-links
description: Project Apex 双向链接系统。在题目之间建立/删除/查询链接（变式/同考点/解法相似/进阶/基础/对比/母题-子题）、自动维护反向链接、计算链接强度、推荐可能关联的题目。当任务涉及构建题目知识网络、查找关联题或管理题目互链时使用。
---

# apex-links

## 何时使用

- 在题目之间建立关联（变式、同考点、进阶等）
- 查看某题的正向链接与反向链接（backlinks）
- 自动推荐可能关联的题目并一键建链

## 核心 API

| 名称 | 说明 |
|------|------|
| `LinkManager(db).add_link/remove_link/get_links` | 链接增删查（direction: outgoing/incoming/both） |
| `LinkManager.update_link_strength / get_link_types` | 改强度 / 列类型 |
| `compute_strength(...)` | 四维度强度计算（知识0.4/解法0.3/分类0.2/难度0.1） |
| `suggest_links(db, qid)` / `confirm_suggestion` | 关联推荐 / 一键确认 |

## 约束

- 链接单行有向存储；反向链接通过 `direction="incoming"` 查询，无需重复建链。
- 同 from/to/type 重复建链抛 `DuplicateLinkError`；自链抛 `SelfLinkError`。
- 自动链接强度按相似度计算；手动链接默认 0.5，可显式指定。
