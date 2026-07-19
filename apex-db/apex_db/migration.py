"""数据库版本管理与自动迁移。

每个迁移是一个 ``(target_version, migrate_fn)``，``migrate_fn(conn)`` 在一个
事务内把 schema 从 ``target_version - 1`` 升级到 ``target_version``。
:func:`migrate` 会按版本顺序应用所有「比当前版本新」的迁移，每步成功后
递增 ``PRAGMA user_version``，因此升级中途失败不会留下半截 schema。
"""

from __future__ import annotations

import sqlite3
from typing import Callable

from .database import CURRENT_SCHEMA_VERSION, Database
from .exceptions import MigrationError

MigrationFn = Callable[[sqlite3.Connection], None]

_CANONICAL_MEMORY_STATES = """
CREATE TABLE memory_states (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    question_id INTEGER NOT NULL UNIQUE REFERENCES questions(id) ON DELETE CASCADE,
    stability REAL NOT NULL DEFAULT 0.0,
    difficulty REAL NOT NULL DEFAULT 0.0,
    retrievability REAL NOT NULL DEFAULT 0.0,
    repetitions INTEGER NOT NULL DEFAULT 0,
    lapses INTEGER NOT NULL DEFAULT 0,
    last_review TEXT,
    next_review TEXT,
    is_due INTEGER NOT NULL DEFAULT 1
)
"""


def _v2_fix_memory_states(conn: sqlite3.Connection) -> None:
    """修复遗留库中 ``memory_states.last_review/next_review`` 的旧 ``NOT NULL`` 约束。

    旧库这两列为 ``TIMESTAMP NOT NULL``，而规范 schema 为可空 ``TEXT``；默认 None 的
    ``MemoryState`` 在旧库 ``add_question(init_memory=True)`` 会触发 NOT NULL 约束直接崩，
    导致**任何新题都进不去**。这里把表重建为规范 schema 并保留原有数据。

    幂等：若该两列已可空（新库或已修过的库）则原样跳过，避免无谓搬数据。
    """
    info = conn.execute("PRAGMA table_info(memory_states)").fetchall()
    if not info:  # 表不存在：交由 initialize 的规范 DDL 建表
        return
    cols = [row["name"] for row in info]
    needs = any(
        row["name"] in ("last_review", "next_review") and row["notnull"] for row in info
    )
    if not needs:
        return
    # 旧表重命名 → 建规范表 → 拷回两表共有列 → 删旧表。memory_states 不被其它表引用，
    # 重建不触发外键级联问题。
    shared = [c for c in cols if c in {
        "id", "question_id", "stability", "difficulty", "retrievability",
        "repetitions", "lapses", "last_review", "next_review", "is_due",
    }]
    col_list = ", ".join(shared)
    conn.execute("ALTER TABLE memory_states RENAME TO _memory_states_legacy")
    conn.execute(_CANONICAL_MEMORY_STATES)
    conn.execute(
        f"INSERT INTO memory_states ({col_list}) SELECT {col_list} FROM _memory_states_legacy"
    )
    conn.execute("DROP TABLE _memory_states_legacy")


def _v3_question_types(conn: sqlite3.Connection) -> None:
    """questions 增加题型体系列：question_type（fill/single_choice/multi_choice/solution）
    与 options（选择题选项 JSON 数组）。

    幂等：列已存在（新库由规范 DDL 直接建出）则跳过。
    """
    cols = {row["name"] for row in conn.execute("PRAGMA table_info(questions)").fetchall()}
    if not cols:  # 表不存在：交由 initialize 的规范 DDL 建表
        return
    if "question_type" not in cols:
        conn.execute(
            "ALTER TABLE questions ADD COLUMN question_type TEXT NOT NULL DEFAULT 'fill'"
        )
    if "options" not in cols:
        conn.execute("ALTER TABLE questions ADD COLUMN options TEXT NOT NULL DEFAULT '[]'")


def _v4_reclassify_question_types(conn: sqlite3.Connection) -> None:
    """把误标为 fill 的解答大题重标为 solution。

    历史 seed / 规则导入不推断题型，含"求证/证明/归纳法/多问 (1)(2)"的大题一律
    默认 fill，判题按填空精确匹配几乎恒判错（学生答什么都判错）。按启发式一次性纠正：
    只动仍为 fill 且无选项、且命中解答题信号的行；选择题、已是 solution 的不动。
    口径与 apex_db.models.infer_question_type 保持一致。幂等（重跑不再有匹配行）。
    """
    cols = {row["name"] for row in conn.execute("PRAGMA table_info(questions)").fetchall()}
    if "question_type" not in cols:
        return  # 表或列不存在（新库由规范 DDL 建出后无需重标）
    conn.execute(
        "UPDATE questions SET question_type = 'solution' "
        "WHERE question_type = 'fill' "
        "  AND (options IS NULL OR options = '' OR options = '[]') "
        "  AND ("
        "    content LIKE '%求证%' OR content LIKE '%证明%' OR content LIKE '%试证%' "
        "    OR content LIKE '%归纳法%' OR content LIKE '%试讨论%' "
        "    OR ((content LIKE '%(1)%' OR content LIKE '%（1）%') "
        "        AND (content LIKE '%(2)%' OR content LIKE '%（2）%'))"
        "  )"
    )


def _v5_ability_information(conn: sqlite3.Connection) -> None:
    """v4 → v5：user_ability 补 information 列（累积 Fisher 信息）。

    HO-DINA/IRT 的在线牛顿步与置信度（SE=1/√I）都依赖累积信息，但旧表
    没有该列、引擎从不回写——θ 步长与置信度一直用 0.18×答题数估算。
    存量行按同一口径回填初值，之后由引擎真实累积。"""
    cols = {r["name"] for r in conn.execute("PRAGMA table_info(user_ability)")}
    if "information" not in cols and cols:
        conn.execute("ALTER TABLE user_ability ADD COLUMN information REAL NOT NULL DEFAULT 1.0")
        conn.execute("UPDATE user_ability SET information = 1.0 + 0.18 * COALESCE(total_questions, 0)")


# 迁移注册表：从 v1 起若需升级，在此追加 (目标版本, 迁移函数)。
MIGRATIONS: list[tuple[int, MigrationFn]] = [
    (2, _v2_fix_memory_states),
    (3, _v3_question_types),
    (4, _v4_reclassify_question_types),
    (5, _v5_ability_information),
]


def migrate(
    db: Database,
    *,
    target_version: int = CURRENT_SCHEMA_VERSION,
    migrations: list[tuple[int, MigrationFn]] | None = None,
) -> int:
    """把数据库从当前版本迁移到目标版本。

    Args:
        db: 数据库实例。
        target_version: 目标 schema 版本，默认当前代码版本。
        migrations: 迁移列表，默认使用内置 :data:`MIGRATIONS`。

    Returns:
        迁移后的版本号。

    Raises:
        MigrationError: 某一步迁移失败（该步已回滚，版本停在上一成功步）。
    """
    registry = sorted(migrations if migrations is not None else MIGRATIONS)
    current = db.get_user_version()

    if current > target_version:
        raise MigrationError(
            f"数据库版本（{current}）高于代码支持的版本（{target_version}）。\n"
            f"修复建议：升级 apex-db 到更新版本，避免用旧代码打开新库。"
        )

    for version, fn in registry:
        if current < version <= target_version:
            try:
                with db.transaction() as conn:
                    fn(conn)
                    # 版本更新放在同一事务内，迁移失败则整体回滚
                    conn.execute(f"PRAGMA user_version = {int(version)}")
                current = version
            except Exception as exc:
                raise MigrationError(
                    f"迁移到 v{version} 失败：{exc}。\n"
                    f"修复建议：数据未损坏（已回滚到 v{current}）；请修正迁移脚本后重试。"
                ) from exc

    # 没有显式迁移但需要对齐版本号（如全新库初始化后）。
    if current < target_version and not registry:
        db.set_user_version(target_version)
        current = target_version

    return current


def needs_migration(db: Database, *, target_version: int = CURRENT_SCHEMA_VERSION) -> bool:
    """判断数据库是否需要迁移。"""
    return db.get_user_version() < target_version
