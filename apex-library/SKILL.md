---
name: apex-library
description: Project Apex 题库业务层。添加/更新/删除/查询题目（含详情聚合与软删除）、多条件筛选搜索题库、批量操作（增删改/打标签/归类）、题库统计、重复检测（文本+数学）。当任务涉及管理题库、找题、批量处理或查重时使用。
---

# apex-library

## 何时使用

- 增删改查题目、获取题目完整详情
- 多条件筛选/全文搜索/排序/分页题库
- 批量添加/更新/删除/打标签/归类
- 题库统计、重复题检测

## 核心 API

| 名称 | 说明 |
|------|------|
| `add_question / update_question / delete_question / restore_question` | CRUD（软删除可恢复） |
| `get_question_detail(db, id)` | 聚合解法/知识点/标签/链接/记忆/作答 |
| `search_questions(db, query, filter=SearchFilter(...), page=...)` | 筛选搜索 |
| `batch.batch_add/update/delete/tag/classify` | 批量（进度+失败隔离） |
| `get_library_stats(db)` | 题库统计 |
| `find_duplicates(db, text)` / `is_duplicate` | 重复检测（文本+数学等价） |

## 约束

- 软删除用 system_config 维护已删除集合，不改 db schema；搜索默认排除软删除题。
- 重复检测：先文本相似度（默认阈值 0.9），未命中再用 apex-math 判数学等价。
- 批量操作单条失败只记录不中断；耗时归类委托 apex-classifier。
