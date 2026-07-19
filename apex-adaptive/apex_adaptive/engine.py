"""自适应学习门面（v7.0：HO-DINA 认知诊断 + 高阶能力 θ）。

对外接口与旧版保持一致（record_answer / is_too_easy / recommended_difficulty /
get_weak_kps / get_mastered_kps / get_recommendation / skip_question…），
内部由 :class:`HODINAEngine` 统一驱动，替换原 BKT + IRT 两套模型。

持久化：
    user_ability            高阶能力 θ、累积信息、答题数（单行）。
    user_knowledge_states   每知识点掌握概率 p_mastered（HO-DINA 的 P(α=1)）。
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from apex_db import Database
from apex_db.crud._engine import count, update_fields

from .cognitive_diagnosis import HODINAEngine


def _now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


class AdaptiveEngine:
    """自适应学习引擎门面（HO-DINA 驱动）。

    用法::

        engine = AdaptiveEngine(db)
        engine.record_answer(question_difficulty=0.7, correct=True, knowledge_ids=[3, 7])
        if engine.is_too_easy(0.3):
            engine.skip_question(42)
        rec = engine.get_recommendation()
    """

    def __init__(self, db: Database) -> None:
        self._db = db
        self._model: HODINAEngine | None = None

    # ── 模型加载 / θ 持久化 ───────────────────────────────────────
    @property
    def model(self) -> HODINAEngine:
        if self._model is None:
            self._model = self._load_model()
        return self._model

    @property
    def theta(self) -> float:
        return self.model.theta

    def _load_model(self) -> HODINAEngine:
        rows = self._db.query_all(
            "SELECT * FROM user_ability ORDER BY id DESC LIMIT 1"
        )
        if rows:
            r = rows[0]
            d: dict[str, Any] = {
                "theta": float(r["theta"]),
                "total_questions": int(r["total_questions"] or 0),
            }
            # information 列可能不存在（旧 schema）→ from_dict 按答题数估算
            try:
                if r["information"] is not None:
                    d["theta_info"] = float(r["information"])
            except (KeyError, IndexError, TypeError):
                pass
            return HODINAEngine.from_dict(d)
        return HODINAEngine()

    def _save_model(self) -> None:
        now = _now_iso()
        m = self.model
        row = self._db.query_one("SELECT id FROM user_ability ORDER BY id DESC LIMIT 1")
        if row:
            update_fields(self._db, "user_ability", int(row["id"]), {
                "theta": m.theta,
                "information": m.theta_info,
                "total_questions": m.total_questions,
                "last_updated": now,
            })
        else:
            self._db.execute(
                "INSERT INTO user_ability (theta, information, total_questions, last_updated) "
                "VALUES (?, ?, ?, ?)",
                (m.theta, m.theta_info, m.total_questions, now),
            )

    # ── 技能掌握度持久化（user_knowledge_states.p_mastered）────────
    def _load_mastery(self, skill_ids: list[int]) -> None:
        """把这些技能已有的掌握度灌进模型，未见过的留给 θ 冷启动。"""
        if not skill_ids:
            return
        placeholders = ",".join("?" * len(skill_ids))
        rows = self._db.query_all(
            f"SELECT knowledge_point_id, p_mastered FROM user_knowledge_states "
            f"WHERE knowledge_point_id IN ({placeholders})", tuple(skill_ids))
        for r in rows:
            self.model.mastery[int(r["knowledge_point_id"])] = float(r["p_mastered"])

    def _save_mastery(self, skill_id: int, p_mastered: float, correct: bool) -> None:
        now = _now_iso()
        cur = self._db.execute(
            "UPDATE user_knowledge_states SET p_mastered = ?, last_updated = ?, "
            "total_attempts = total_attempts + 1, "
            "correct_attempts = correct_attempts + ? "
            "WHERE knowledge_point_id = ?",
            (p_mastered, now, 1 if correct else 0, skill_id),
        )
        if getattr(cur, "rowcount", 0) == 0:
            self._db.execute(
                "INSERT INTO user_knowledge_states "
                "(knowledge_point_id, p_mastered, total_attempts, correct_attempts, last_updated) "
                "VALUES (?, ?, 1, ?, ?)",
                (skill_id, p_mastered, 1 if correct else 0, now),
            )

    # ── 核心：记录一次作答 ────────────────────────────────────────
    def record_answer(self, question_difficulty: float, correct: bool,
                      knowledge_ids: list[int] | None = None,
                      question_type: str = "fill") -> dict[str, Any]:
        """记录一次答题，更新高阶能力 θ 与题目全部知识点的掌握概率。

        Args:
            question_difficulty: 题目难度系数 0-1。
            correct: 是否答对。
            knowledge_ids: 题目关联的知识点 ID（Q 矩阵行，支持多知识点合取）。
            question_type: 题型，决定 slip/guess/transit。
        """
        skills = [int(s) for s in (knowledge_ids or [])]
        self._load_mastery(skills)
        updates = self.model.record(question_difficulty, correct, skills, question_type)
        self._save_model()
        for kp_id, p in updates.items():
            self._save_mastery(kp_id, p, correct)
        return {
            "theta": self.model.theta,
            "theta_se": self.model.standard_error,
            "total_questions": self.model.total_questions,
            "mastery_updates": updates,
        }

    # ── 难度判断 / 推荐 ───────────────────────────────────────────
    def is_too_easy(self, question_difficulty: float, threshold: float = 1.5) -> bool:
        return self.model.is_too_easy(question_difficulty, threshold)

    def recommended_difficulty(self) -> float:
        return self.model.recommended_difficulty()

    def get_skill_mastery(self, knowledge_point_id: int) -> float:
        """某知识点当前掌握概率（DB 优先，无记录则 θ 冷启动先验）。"""
        row = self._db.query_one(
            "SELECT p_mastered FROM user_knowledge_states WHERE knowledge_point_id = ?",
            (knowledge_point_id,))
        if row:
            return float(row["p_mastered"])
        return self.model.prior_mastery()

    def get_mastered_kps(self, threshold: float = 0.85) -> list[int]:
        rows = self._db.query_all(
            "SELECT knowledge_point_id FROM user_knowledge_states WHERE p_mastered >= ?",
            (threshold,))
        return [int(r["knowledge_point_id"]) for r in rows]

    def get_weak_kps(self, top_n: int = 10) -> list[dict]:
        """最薄弱知识点。未作答过的知识点用 θ 冷启动先验参与排序——
        此前按 COALESCE(…, 0.0) 把"从没学过"恒排最前，与模型自身的
        先验口径（σ(θ)≈0.5）矛盾：未见过 ≠ 掌握为零。"""
        prior = self.model.prior_mastery()
        rows = self._db.query_all(
            "SELECT kp.id, kp.name, kp.domain, kp.module, uks.p_mastered "
            "FROM knowledge_points kp "
            "LEFT JOIN user_knowledge_states uks ON uks.knowledge_point_id = kp.id "
            "ORDER BY COALESCE(uks.p_mastered, ?) ASC LIMIT ?",
            (prior, top_n))
        return [
            {"id": int(r["id"]), "name": r["name"], "domain": r["domain"],
             "module": r["module"],
             "p_mastered": float(r["p_mastered"]) if r["p_mastered"] is not None else round(prior, 3)}
            for r in rows
        ]

    # ── 一键跳过 ──────────────────────────────────────────────────
    def skip_question(self, question_id: int, reason: str = "skipped_too_easy") -> None:
        row = self._db.query_one(
            "SELECT id FROM user_question_states WHERE question_id = ?", (question_id,))
        now = _now_iso()
        if row:
            update_fields(self._db, "user_question_states", int(row["id"]), {
                "state": reason, "marked_at": now,
            })
        else:
            self._db.execute(
                "INSERT INTO user_question_states (question_id, state, marked_at) VALUES (?, ?, ?)",
                (question_id, reason, now))

    def mark_mastered(self, question_id: int) -> None:
        self.skip_question(question_id, "mastered")

    def get_skipped_count(self, difficulty_below: float = 0.5) -> int:
        return count(self._db, "user_question_states", "state = 'skipped_too_easy'")

    # ── 推荐 ──────────────────────────────────────────────────────
    def get_recommendation(self) -> dict[str, Any]:
        theta = self.model.theta
        rec_diff = self.recommended_difficulty()
        weak = self.get_weak_kps(5)
        if theta < -1.0:
            level_label = "基础薄弱"
        elif theta < 0.5:
            level_label = "中等水平"
        elif theta < 1.5:
            level_label = "良好"
        else:
            level_label = "优秀"
        return {
            "theta": theta,
            "theta_se": self.model.standard_error,
            "level": level_label,
            "recommended_difficulty": round(rec_diff, 2),
            "total_questions": self.model.total_questions,
            "weak_knowledge_points": weak,
            "mastered_count": len(self.get_mastered_kps()),
        }
