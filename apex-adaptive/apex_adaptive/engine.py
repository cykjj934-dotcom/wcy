"""自适应学习门面。

整合 IRT + BKT + 知识图谱，提供统一的自适应学习接口。
"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from apex_db import Database
from apex_db.crud._engine import count, get_by_id, insert, list_rows, update_fields

from .bkt import BKTEngine
from .irt import IRTEngine


def _now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


class AdaptiveEngine:
    """自适应学习引擎门面。

    用法::

        engine = AdaptiveEngine(db)
        # 更新能力值
        engine.record_answer(question_difficulty=0.7, correct=True, knowledge_ids=[3, 7])
        # 判断是否太简单
        if engine.is_too_easy(question_difficulty=0.3):
            engine.skip_similar(question_id=42)
        # 获取推荐
        rec = engine.get_recommendation()
    """

    def __init__(self, db: Database) -> None:
        """初始化自适应引擎。

        Args:
            db: apex-db Database 实例。
        """
        self._db = db
        self._irt: IRTEngine | None = None
        self._bkt_cache: dict[int, BKTEngine] = {}

    # ── IRT 能力估计 ──────────────────────────────────────────────

    @property
    def irt(self) -> IRTEngine:
        """获取（懒加载）IRT 引擎。"""
        if self._irt is None:
            self._irt = self._load_irt()
        return self._irt

    def _load_irt(self) -> IRTEngine:
        rows = self._db.query_all("SELECT * FROM user_ability ORDER BY id DESC LIMIT 1")
        if rows:
            r = rows[0]
            return IRTEngine(theta=float(r["theta"]), learning_rate=0.1)
        return IRTEngine()

    def _save_irt(self) -> None:
        now = _now_iso()
        row = self._db.query_one("SELECT id FROM user_ability ORDER BY id DESC LIMIT 1")
        if row:
            update_fields(self._db, "user_ability", int(row["id"]), {
                "theta": self.irt.theta,
                "total_questions": self.irt.total_questions,
                "last_updated": now,
            })
        else:
            self._db.execute(
                "INSERT INTO user_ability (theta, total_questions, last_updated) VALUES (?, ?, ?)",
                (self.irt.theta, self.irt.total_questions, now),
            )

    def record_answer(
        self,
        question_difficulty: float,
        correct: bool,
        knowledge_ids: list[int] | None = None,
    ) -> dict[str, Any]:
        """记录一次答题并更新所有模型。

        Args:
            question_difficulty: 题目难度（L1=0.2, L2=0.4, L3=0.6, L4=0.8, L5=0.95）。
            correct: 是否答对。
            knowledge_ids: 关联的知识点 ID 列表。

        Returns:
            更新结果快照。
        """
        b = self._irt_to_b(question_difficulty)
        self.irt.update(b, correct)
        self._save_irt()

        bkt_updates: dict[int, float] = {}
        for kp_id in (knowledge_ids or []):
            bkt = self.get_bkt(kp_id)
            bkt_updates[kp_id] = bkt.update(correct)
            self._save_bkt(kp_id, bkt)

        return {
            "theta": self.irt.theta,
            "total_questions": self.irt.total_questions,
            "bkt_updates": bkt_updates,
        }

    # ── 难度转换 ──────────────────────────────────────────────────

    @staticmethod
    def _irt_to_b(difficulty: float) -> float:
        """L1-L5 难度系数 → IRT b 值（-3 到 3）。"""
        return (difficulty - 0.5) * 3.0

    @staticmethod
    def _b_to_difficulty(b: float) -> float:
        """IRT b 值 → L1-L5 难度系数。"""
        return max(0.1, min(1.0, b / 3.0 + 0.5))

    def is_too_easy(self, question_difficulty: float, threshold: float = 1.5) -> bool:
        """判断题目是否对当前用户太简单。"""
        b = self._irt_to_b(question_difficulty)
        return self.irt.is_too_easy(b, threshold)

    def recommended_difficulty(self) -> float:
        """推荐难度（L1-L5 制）。"""
        b = self.irt.recommended_difficulty()
        return self._b_to_difficulty(b)

    # ── BKT 知识追踪 ──────────────────────────────────────────────

    def get_bkt(self, knowledge_point_id: int) -> BKTEngine:
        """获取某知识点的 BKT 模型（带缓存）。"""
        if knowledge_point_id in self._bkt_cache:
            return self._bkt_cache[knowledge_point_id]
        bkt = self._load_bkt(knowledge_point_id)
        self._bkt_cache[knowledge_point_id] = bkt
        return bkt

    def _load_bkt(self, kp_id: int) -> BKTEngine:
        row = self._db.query_one(
            "SELECT * FROM user_knowledge_states WHERE knowledge_point_id = ?", (kp_id,)
        )
        if row:
            return BKTEngine(
                p_init=float(row["p_mastered"]),
                p_transit=float(row["p_transit"]),
                p_guess=float(row["p_guess"]),
                p_slip=float(row["p_slip"]),
            )
        return BKTEngine()

    def _save_bkt(self, kp_id: int, bkt: BKTEngine) -> None:
        now = _now_iso()
        row = self._db.query_one(
            "SELECT id FROM user_knowledge_states WHERE knowledge_point_id = ?", (kp_id,)
        )
        if row:
            update_fields(self._db, "user_knowledge_states", int(row["id"]), {
                "p_mastered": bkt.p_mastered,
                "total_attempts": bkt.attempts,
                "correct_attempts": bkt._correct,
                "last_updated": now,
            })
        else:
            self._db.execute(
                "INSERT INTO user_knowledge_states "
                "(knowledge_point_id, p_mastered, total_attempts, correct_attempts, last_updated) "
                "VALUES (?, ?, ?, ?, ?)",
                (kp_id, bkt.p_mastered, bkt.attempts, bkt._correct, now),
            )

    def get_mastered_kps(self, threshold: float = 0.85) -> list[int]:
        """返回已掌握的知识点 ID 列表。"""
        rows = self._db.query_all(
            "SELECT knowledge_point_id FROM user_knowledge_states WHERE p_mastered >= ?",
            (threshold,),
        )
        return [int(r["knowledge_point_id"]) for r in rows]

    def get_weak_kps(self, top_n: int = 10) -> list[dict]:
        """返回最薄弱的知识点（掌握度最低的 top_n 个）。"""
        rows = self._db.query_all(
            "SELECT kp.id, kp.name, kp.domain, kp.module, uks.p_mastered "
            "FROM knowledge_points kp "
            "LEFT JOIN user_knowledge_states uks ON uks.knowledge_point_id = kp.id "
            "ORDER BY COALESCE(uks.p_mastered, 0.0) ASC "
            "LIMIT ?",
            (top_n,),
        )
        return [
            {"id": int(r["id"]), "name": r["name"], "domain": r["domain"],
             "module": r["module"], "p_mastered": float(r["p_mastered"] or 0.0)}
            for r in rows
        ]

    # ── 一键跳过 ──────────────────────────────────────────────────

    def skip_question(self, question_id: int, reason: str = "skipped_too_easy") -> None:
        """标记题目为跳过。

        Args:
            question_id: 题目 ID。
            reason: 跳过原因（skipped_too_easy / skipped_too_hard）。
        """
        row = self._db.query_one(
            "SELECT id FROM user_question_states WHERE question_id = ?", (question_id,)
        )
        now = _now_iso()
        if row:
            update_fields(self._db, "user_question_states", int(row["id"]), {
                "state": reason, "marked_at": now,
            })
        else:
            self._db.execute(
                "INSERT INTO user_question_states (question_id, state, marked_at) VALUES (?, ?, ?)",
                (question_id, reason, now),
            )

    def mark_mastered(self, question_id: int) -> None:
        """标记题目为已掌握。"""
        self.skip_question(question_id, "mastered")

    def get_skipped_count(self, difficulty_below: float = 0.5) -> int:
        """获取可一键跳过的简单题数量。"""
        return count(
            self._db, "user_question_states",
            "state = 'skipped_too_easy'",
        )

    # ── 推荐 ──────────────────────────────────────────────────────

    def get_recommendation(self) -> dict[str, Any]:
        """获取学习推荐。

        Returns:
            包含推荐难度、薄弱知识点、建议等的字典。
        """
        theta = self.irt.theta
        rec_diff = self.recommended_difficulty()
        weak = self.get_weak_kps(5)

        # 能力值分级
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
            "level": level_label,
            "recommended_difficulty": round(rec_diff, 2),
            "total_questions": self.irt.total_questions,
            "weak_knowledge_points": weak,
            "mastered_count": len(self.get_mastered_kps()),
        }
