---
name: apex-tags
description: Project Apex 标签体系。创建/删除/查询标签、给题目打标签、按标签筛选题目、初始化系统标签、生成智能标签（最近做错/即将遗忘/高频考点/薄弱知识点）、标签云与统计。当任务涉及给题目分类打标签、按标签筛选或组织题库时使用。
---

# apex-tags

## 何时使用

- 给题目打标签、按标签筛选题目
- 使用系统标签（经典题/易错题/题型等）
- 生成智能标签（动态：最近7天做错、即将遗忘、高频考点、薄弱知识点）
- 标签云、标签使用统计

## 核心 API

| 名称 | 说明 |
|------|------|
| `TagManager(db).create_tag/update_tag/delete_tag` | 标签 CRUD |
| `add_tag_to_question / remove_tag_from_question / get_question_tags` | 关联 |
| `add_tags_to_questions / remove_tags_from_questions` | 批量 |
| `get_tag_stats / seed_system_tags` | 统计 / 初始化系统标签 |
| `generate_smart_tags(db)` | 智能标签（动态计算，不落库） |
| `filter_by_tags(db, ids, mode)` / `search_tags` / `tag_cloud` | 筛选/搜索/标签云 |

## 约束

- 系统标签不可删除/改名（`is_system_tag` 判断）。
- 删除标签会级联删除其题目关联；有关联时需显式 `delete_associations=True`。
- 智能标签是虚拟的（按学习数据实时计算），不写入 tags 表。
