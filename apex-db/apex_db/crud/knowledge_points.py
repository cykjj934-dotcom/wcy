"""知识点图谱（knowledge_points）与用户状态 CRUD。"""

from __future__ import annotations

from ..database import Database
from ..models import KnowledgePoint, UserAbility, UserKnowledgeState, UserQuestionState
from . import _engine as E

_KP_TABLE = "knowledge_points"
_UQS_TABLE = "user_question_states"
_UKS_TABLE = "user_knowledge_states"
_UA_TABLE = "user_ability"


# ── 知识点 ──────────────────────────────────────────────────────

def create_kp(db: Database, kp: KnowledgePoint) -> int:
    """创建知识点。"""
    return E.insert(db, _KP_TABLE, kp)


def get_kp(db: Database, kp_id: int) -> KnowledgePoint | None:
    """按 id 获取知识点。"""
    return E.get_by_id(db, _KP_TABLE, KnowledgePoint, kp_id)


def get_kp_by_code(db: Database, code: str) -> KnowledgePoint | None:
    """按编码获取知识点。"""
    rows = E.list_rows(db, _KP_TABLE, KnowledgePoint, where="code = ?", params=(code,), limit=1)
    return rows[0] if rows else None


def list_kp_by_domain(db: Database, domain: str) -> list[KnowledgePoint]:
    """按领域列出知识点。"""
    return E.list_rows(db, _KP_TABLE, KnowledgePoint, where="domain = ?", params=(domain,))


def list_kp_by_module(db: Database, module: str) -> list[KnowledgePoint]:
    """按板块列出知识点。"""
    return E.list_rows(db, _KP_TABLE, KnowledgePoint, where="module = ?", params=(module,))


def list_kp_by_parent(db: Database, parent_id: int) -> list[KnowledgePoint]:
    """列出子知识点。"""
    return E.list_rows(
        db, _KP_TABLE, KnowledgePoint, where="parent_id = ?", params=(parent_id,)
    )


def count_kp(db: Database) -> int:
    """知识点总数。"""
    return E.count(db, _KP_TABLE)


# ── 用户题目状态 ───────────────────────────────────────────────

def set_question_state(db: Database, question_id: int, state: str, marked_at: str) -> None:
    """设置用户题目状态（upsert）。"""
    row = db.query_one(
        f"SELECT id FROM {_UQS_TABLE} WHERE question_id = ?", (question_id,)
    )
    if row:
        E.update_fields(db, _UQS_TABLE, int(row["id"]), {"state": state, "marked_at": marked_at})
    else:
        db.execute(
            f"INSERT INTO {_UQS_TABLE} (question_id, state, marked_at) VALUES (?, ?, ?)",
            (question_id, state, marked_at),
        )


def get_question_state(db: Database, question_id: int) -> str:
    """获取用户对某题的状态，默认 normal。"""
    row = db.query_one(
        f"SELECT state FROM {_UQS_TABLE} WHERE question_id = ?", (question_id,)
    )
    return row["state"] if row else "normal"


def count_skipped(db: Database, state: str = "skipped_too_easy") -> int:
    """统计跳过题目数。"""
    return E.count(db, _UQS_TABLE, where="state = ?", params=(state,))


# ── 用户知识点掌握状态 ─────────────────────────────────────────

def get_knowledge_state(db: Database, kp_id: int) -> UserKnowledgeState | None:
    """获取用户对某知识点的 BKT 状态。"""
    rows = E.list_rows(
        db, _UKS_TABLE, UserKnowledgeState,
        where="knowledge_point_id = ?", params=(kp_id,), limit=1,
    )
    return rows[0] if rows else None


def upsert_knowledge_state(db: Database, state: UserKnowledgeState) -> None:
    """创建或更新 BKT 状态。"""
    row = db.query_one(
        f"SELECT id FROM {_UKS_TABLE} WHERE knowledge_point_id = ?", (state.knowledge_point_id,)
    )
    if row:
        E.update_fields(db, _UKS_TABLE, int(row["id"]), {
            "p_mastered": state.p_mastered,
            "total_attempts": state.total_attempts,
            "correct_attempts": state.correct_attempts,
            "last_updated": state.last_updated,
        })
    else:
        E.insert(db, _UKS_TABLE, state, exclude={"id"})


def list_weak_kps(db: Database, top_n: int = 10) -> list[dict]:
    """薄弱知识点（掌握度最低）。"""
    rows = db.query_all(
        "SELECT kp.id, kp.name, kp.domain, kp.module, "
        "COALESCE(uks.p_mastered, 0.0) AS p_mastered "
        "FROM knowledge_points kp "
        "LEFT JOIN user_knowledge_states uks ON uks.knowledge_point_id = kp.id "
        "ORDER BY p_mastered ASC LIMIT ?",
        (top_n,),
    )
    return [dict(r) for r in rows]


# ── 用户能力值 ─────────────────────────────────────────────────

def get_ability(db: Database) -> UserAbility:
    """获取用户 IRT 能力值。"""
    rows = E.list_rows(db, _UA_TABLE, UserAbility, order_by="id DESC", limit=1)
    return rows[0] if rows else UserAbility()


def upsert_ability(db: Database, ability: UserAbility) -> None:
    """创建或更新能力值。"""
    row = db.query_one(f"SELECT id FROM {_UA_TABLE} ORDER BY id DESC LIMIT 1")
    if row:
        E.update_fields(db, _UA_TABLE, int(row["id"]), {
            "theta": ability.theta,
            "total_questions": ability.total_questions,
            "last_updated": ability.last_updated,
        })
    else:
        E.insert(db, _UA_TABLE, ability, exclude={"id"})
