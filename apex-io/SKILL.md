---
name: apex-io
description: Project Apex 多格式导入导出。导出 Apex 原生（可加密）/JSON/Markdown/Excel/CSV/Anki/Quizlet，导入 Apex/JSON/Markdown/Word/Text/CSV，范围与内容选择、冲突处理（跳过/覆盖/合并/重命名）、自动去重。当任务涉及数据迁移、导入导出、备份分享题库时使用。
---

# apex-io

## 何时使用

- 导出题库为多种格式（备份/迁移/分享/打印/导入 Anki/Quizlet）
- 从多种格式导入题目（含冲突处理与去重）
- 完整数据迁移（Apex 原生格式，可加密）

## 核心 API

| 名称 | 说明 |
|------|------|
| `Exporter(db).export(fmt, path, scope=, content=, encrypt=)` | 导出 → `ExportResult` |
| `Exporter(db).select_questions(scope)` | 按范围选题 |
| `Importer(db).preview(path)` | 导入预览（标注冲突） |
| `Importer(db).import_file(path, strategy=, auto_dedup=)` | 导入 → `ImportResult` |
| `Importer(db).import_questions(list, strategy=)` | 导入 dict 列表 |
| `detect_format(path)` | 按后缀识别格式 |
| `submit_export_job / submit_import_job` | 异步执行 |

## 格式

- **导出**：apex / json / markdown / excel / csv / anki / quizlet
- **导入**：apex / json / markdown / word(.docx) / text / csv

## 范围与内容

- `ExportScope(all/category/tag_id/difficulty 范围/premium_only/mistakes_only/question_ids)`
- `ExportContent(answer/solutions/knowledge/tags/memory_state/attempts)`；`.full()` 完整、`.minimal()` 仅题面答案

## 冲突策略

跳过 SKIP（保留已有）· 覆盖 OVERWRITE · 合并 MERGE（保留两者）· 重命名 RENAME（加后缀）

## 约束

- Apex 原生格式是 JSON 信封，payload 可用 apex-crypto AES-256-GCM 加密；解密失败抛 `DecryptError`。
- Excel 导出需可选依赖 openpyxl，缺失抛 `OptionalDependencyError`（CSV 始终可用）。
- Anki/Quizlet 导出为对应工具可导入的 TSV 文本（保留知识点为标签）。
- Word/Text/Markdown 导入复用 apex-import 的解析器。
