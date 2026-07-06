# apex-import

Project Apex 的文档导入解析模块。从 Word/文本/Markdown 导入题目，自动解析、拆分、结构化、批量入库。

## 功能

- **官方 Markdown 模板** `parse_markdown`：YAML front matter（分类/难度/标签/来源）+ `## 题目/答案/解析/方法X`，支持多种解法、LaTeX。
- **Word 解析** `parse_word_doc`：.docx 自动识别题号分隔、选项、答案、解析。
- **文本解析** `parse_text`：智能识别题号（1./①/一、）、选项（A.B.C.D）、【答案】【解析】。
- **批量导入** `import_batch`：多文件、进度回调、自动去重、**错误详情报告**（题号/原文/失败原因分类）。
- **导入预览** `preview_import` / `commit_preview`：入库前预览解析结果，可编辑后再确认。
- **导入历史与回滚** `ImportHistory`：记录每次导入，可回滚（删除导入的题）。

## 官方 Markdown 模板

```markdown
---
分类: 函数 > 导数应用
难度: 中等
来源: 2023高考真题
标签: [经典题, 压轴题]
---

## 题目
已知 $f(x)=x^3-3x^2+2$，求单调区间和极值。

## 答案
...

## 解析
...
```

## 快速上手

```python
from apex_import import preview_import, commit_preview, import_batch, ImportHistory

preview = preview_import("题库.md")
print(f"解析出 {preview.count} 题（{preview.valid_count} 有效）")
result = commit_preview(db, preview, dedup=True)
print(result.error_report())

# 回滚
ImportHistory(db).rollback(result.import_record_id)
```

## 测试

```bash
uv run pytest apex-import/tests
```
