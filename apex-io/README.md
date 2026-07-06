# apex-io

Project Apex 第8批 · 模块 32 —— **多格式导入导出**。

多格式数据导入导出，方便数据迁移、备份、分享。

## 格式支持

| 方向 | 格式 |
|------|------|
| 导出 | Apex 原生（可加密）· JSON · Markdown · Excel · CSV · Anki · Quizlet |
| 导入 | Apex · JSON · Markdown · Word(.docx) · Text · CSV |

## 快速上手

```python
from apex_io import Exporter, Importer, ExportFormat, ExportScope, ExportContent, ConflictStrategy

# 导出好题为 JSON
Exporter(db).export(ExportFormat.JSON, "premium.json",
                    scope=ExportScope(all=False, premium_only=True),
                    content=ExportContent.full())

# 加密的完整备份
Exporter(db).export(ExportFormat.APEX, "backup.apex", encrypt=True)

# 预览后导入
preview = Importer(db).preview("backup.apex")
print(preview.total, preview.conflict_count)
result = Importer(db).import_file("backup.apex", strategy=ConflictStrategy.SKIP)
print(result.to_dict())
```

## 模块结构

| 文件 | 职责 |
|------|------|
| `exporter.py` | 选题 + 序列化 + 分发 |
| `importer.py` | 解析 + 预览 + 冲突入库 |
| `conflict.py` | 冲突检测与策略 |
| `serialize.py` | 题目及关联数据序列化 |
| `formats/` | apex/json/markdown/excel/anki/quizlet |
| `models.py` | 数据模型与枚举 |

## 测试

```bash
uv run pytest apex-io/tests
```
