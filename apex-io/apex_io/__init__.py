"""apex-io — Project Apex 多格式导入导出。

多格式数据导入导出，方便数据迁移、备份、分享：Apex 原生（可加密）/JSON/Markdown/
Excel/CSV/Anki/Quizlet 导出，Apex/JSON/Markdown/Word/Text/CSV 导入；范围与内容选择、
冲突处理（跳过/覆盖/合并/重命名）、自动去重。

典型用法::

    from apex_io import Exporter, Importer, ExportFormat, ConflictStrategy
    Exporter(db).export(ExportFormat.JSON, "out.json")
    Importer(db).import_file("out.json", strategy=ConflictStrategy.SKIP)
"""

from __future__ import annotations

from .conflict import find_conflict, resolve
from .exceptions import (
    ApexIOError,
    DecryptError,
    ExportError,
    ImportError_,
    OptionalDependencyError,
    UnsupportedFormatError,
)
from .exporter import Exporter
from .importer import Importer, detect_format
from .models import (
    ConflictStrategy,
    ExportContent,
    ExportFormat,
    ExportResult,
    ExportScope,
    ImportFormat,
    ImportPreview,
    ImportPreviewItem,
    ImportResult,
)
from .serialize import deserialize_question, serialize_question

__all__ = [
    "ApexIOError",
    "ConflictStrategy",
    "DecryptError",
    "ExportContent",
    "ExportError",
    "ExportFormat",
    "ExportResult",
    "ExportScope",
    "Exporter",
    "ImportError_",
    "ImportFormat",
    "ImportPreview",
    "ImportPreviewItem",
    "ImportResult",
    "Importer",
    "OptionalDependencyError",
    "UnsupportedFormatError",
    "deserialize_question",
    "detect_format",
    "find_conflict",
    "resolve",
    "serialize_question",
]

__version__ = "0.1.0"
