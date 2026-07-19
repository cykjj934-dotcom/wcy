"""apex-seed — Project Apex 种子数据与初始化。

预置知识点体系、经典题库、系统标签、成就定义、方法论模板，并提供首次运行
初始化流程与官方资源包（.apexpack）格式。

典型用法::

    from apex_db import Database, migrate
    from apex_seed import run_initialization, needs_initialization

    db = Database(":memory:"); db.initialize(); migrate(db)
    if needs_initialization(db):
        report = run_initialization(db)
"""

from __future__ import annotations

from . import achievements, knowledge_tree, methodology, questions, tags, courses
from .achievements import get_achievements, seed_achievements
from .courses import seed_courses, SEED_COURSES
from .exceptions import (
    InitializationError,
    ResourcePackError,
    ResourcePackSignatureError,
    SeedError,
)
from .init_flow import (
    InitOptions,
    InitReport,
    mark_key_backup_prompted,
    needs_initialization,
    needs_key_backup_prompt,
    run_initialization,
)
from .knowledge_tree import (
    count_nodes,
    get_knowledge_tree,
    iter_flat,
    seed_knowledge,
)
from .methodology import get_methodologies, seed_methodology
from .questions import (
    difficulty_distribution,
    get_preset_questions,
    seed_questions,
)
from .resource_pack import (
    ResourcePack,
    create_official_pack,
    create_pack,
    generate_keypair,
    import_pack,
    load_pack,
    verify_pack,
)
from .tags import get_system_tags, is_system_tag, seed_tags

__all__ = [
    "InitOptions",
    "InitReport",
    "InitializationError",
    "ResourcePack",
    "ResourcePackError",
    "ResourcePackSignatureError",
    "SEED_COURSES",
    "SeedError",
    "achievements",
    "count_nodes",
    "courses",
    "create_official_pack",
    "create_pack",
    "difficulty_distribution",
    "generate_keypair",
    "get_achievements",
    "get_knowledge_tree",
    "get_methodologies",
    "get_preset_questions",
    "get_system_tags",
    "import_pack",
    "is_system_tag",
    "iter_flat",
    "knowledge_tree",
    "load_pack",
    "mark_key_backup_prompted",
    "methodology",
    "needs_initialization",
    "needs_key_backup_prompt",
    "questions",
    "run_initialization",
    "seed_achievements",
    "seed_courses",
    "seed_knowledge",
    "seed_methodology",
    "seed_questions",
    "seed_tags",
    "tags",
    "verify_pack",
]

__version__ = "0.1.0"
