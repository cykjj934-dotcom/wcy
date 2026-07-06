"""apex-mindmap — Project Apex 思维导图生成。

自动生成各种思维导图，可视化知识体系、发现知识盲区：全库/分类/月度/错题四类导图，
Mermaid/Markdown/OPML 多格式导出，掌握度颜色编码（🟢🟡🔴⚪），节点带题目 id 便于跳转。

典型用法::

    from apex_mindmap import MindmapGenerator
    gen = MindmapGenerator(db)
    mm = gen.full()                          # 全库思维导图
    print(gen.export(mm, "mermaid"))         # 导出 Mermaid
    gen.save(mm, "mindmap.opml")             # 保存 OPML
"""

from __future__ import annotations

from .category_map import generate_category_mindmap
from .exceptions import EmptyMindmapError, MindmapError, UnknownFormatError
from .formats import to_markdown, to_mermaid, to_opml
from .full_map import generate_full_mindmap
from .generator import EXPORTERS, MindmapGenerator, export_mindmap, save_mindmap
from .mistake_map import generate_mistake_mindmap
from .models import Mindmap, MindmapKind, MindNode, mastery_emoji
from .monthly_map import generate_monthly_mindmap

__all__ = [
    "EXPORTERS",
    "EmptyMindmapError",
    "MindNode",
    "Mindmap",
    "MindmapError",
    "MindmapGenerator",
    "MindmapKind",
    "UnknownFormatError",
    "export_mindmap",
    "generate_category_mindmap",
    "generate_full_mindmap",
    "generate_mistake_mindmap",
    "generate_monthly_mindmap",
    "mastery_emoji",
    "save_mindmap",
    "to_markdown",
    "to_mermaid",
    "to_opml",
]

__version__ = "0.1.0"
