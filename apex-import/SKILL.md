---
name: apex-import
description: Project Apex 文档导入解析。从 Word(.docx)/文本/Markdown 解析并拆分题目、批量导入题库（去重+进度+错误报告）、导入前预览、导入历史与回滚。当任务涉及从文档导入题目、批量录入或解析题库文件时使用。
---

# apex-import

## 何时使用

- 从 Word/文本/Markdown 文件导入题目
- 批量导入多个文件（带去重、进度、错误报告）
- 导入前预览解析结果、导入后回滚

## 核心 API

| 名称 | 说明 |
|------|------|
| `parse_markdown / parse_text / parse_word_doc` | 各格式解析为 RawQuestion |
| `preview_import(path)` / `commit_preview(db, preview)` | 预览 / 确认导入 |
| `import_batch(db, file_paths, ...)` | 批量导入（多文件） |
| `ImportHistory(db).list_records / rollback` | 历史 / 回滚 |
| `ImportResult.error_report()` | 错误详情报告 |

## 约束

- 官方 Markdown：YAML front matter（分类/难度/标签/来源）+ `## 题目/答案/解析/方法X`。
- 文本题号支持 1./①/一、；选项 A.B.C.D；答案/解析支持【答案】或 `## 答案` 等标记。
- 导入去重委托 apex-library（文本+数学双重）；历史/回滚记录存于 system_config。
