"""好题标记与管理：标记、自动识别、评分、类型、收藏夹。"""

from __future__ import annotations

import json

from apex_db import Database
from apex_db.crud import questions as questions_crud
from apex_db.crud import reviews as reviews_crud

from .exceptions import NotPremiumError
from .models import PremiumType

# 自动识别好题的质量分阈值。
AUTO_QUALITY_THRESHOLD = 0.7


class PremiumStore:
    """好题可变元数据存储（system_config）。"""

    def __init__(self, db: Database) -> None:
        self._db = db

    def get_rating(self, qid: int) -> int:
        v = reviews_crud.get_config(self._db, f"premium:rating:{qid}", "0")
        try:
            return int(v)
        except (TypeError, ValueError):
            return 0

    def set_rating(self, qid: int, rating: int) -> None:
        reviews_crud.set_config(self._db, f"premium:rating:{qid}", str(max(1, min(5, rating))))

    def get_types(self, qid: int) -> list[PremiumType]:
        raw = reviews_crud.get_config(self._db, f"premium:types:{qid}", "[]")
        try:
            return [PremiumType(v) for v in json.loads(raw)]
        except (json.JSONDecodeError, ValueError, TypeError):
            return []

    def add_type(self, qid: int, ptype: PremiumType) -> None:
        types = self.get_types(qid)
        if ptype not in types:
            types.append(ptype)
            reviews_crud.set_config(
                self._db, f"premium:types:{qid}", json.dumps([t.value for t in types])
            )

    def collections(self) -> dict[str, list[int]]:
        raw = reviews_crud.get_config(self._db, "premium:collections", "{}")
        try:
            return {k: [int(x) for x in v] for k, v in json.loads(raw).items()}
        except (json.JSONDecodeError, TypeError, ValueError):
            return {}

    def save_collections(self, data: dict[str, list[int]]) -> None:
        reviews_crud.set_config(
            self._db, "premium:collections",
            json.dumps({k: sorted(set(v)) for k, v in data.items()}, ensure_ascii=False),
        )


class PremiumManager:
    """好题典藏管理器。"""

    def __init__(self, db: Database) -> None:
        self._db = db
        self._store = PremiumStore(db)

    @property
    def store(self) -> PremiumStore:
        return self._store

    def mark_premium(
        self, question_id: int, *, rating: int = 5, premium_type: PremiumType | None = None
    ) -> None:
        """标记为好题（五星评分 + 类型）。

        Args:
            question_id: 题目 id。
            rating: 1-5 星评分。
            premium_type: 好题类型。

        Raises:
            QuestionNotFoundError: 题目不存在。
        """
        from apex_db.crud.questions import require as require_q

        require_q(self._db, question_id)
        questions_crud.update(self._db, question_id, is_premium=True)
        self._store.set_rating(question_id, rating)
        if premium_type is not None:
            self._store.add_type(question_id, premium_type)
            # 同步底层标志位。
            if premium_type is PremiumType.CLASSIC:
                questions_crud.update(self._db, question_id, is_classic=True)
            elif premium_type is PremiumType.MOTHER:
                questions_crud.update(self._db, question_id, is_mother_question=True)

    def unmark_premium(self, question_id: int) -> None:
        """取消好题标记。"""
        questions_crud.update(self._db, question_id, is_premium=False)

    def auto_identify(self, *, threshold: float = AUTO_QUALITY_THRESHOLD) -> list[int]:
        """自动把高质量分题目识别为好题，返回新标记的 id 列表。"""
        rows = self._db.query_all(
            "SELECT id FROM questions WHERE quality_score >= ? AND is_premium = 0",
            (threshold,),
        )
        marked: list[int] = []
        for r in rows:
            qid = int(r["id"])
            questions_crud.update(self._db, qid, is_premium=True)
            if self._store.get_rating(qid) == 0:
                self._store.set_rating(qid, 4)
            marked.append(qid)
        return marked

    def is_premium(self, question_id: int) -> bool:
        """是否为好题。"""
        q = questions_crud.get(self._db, question_id)
        return bool(q and q.is_premium)

    def get_rating(self, question_id: int) -> int:
        """好题评分（1-5），未评分返回 0。"""
        return self._store.get_rating(question_id)

    def get_types(self, question_id: int) -> list[PremiumType]:
        """好题类型列表。"""
        return self._store.get_types(question_id)

    # ---- 收藏夹 ----

    def create_collection(self, name: str) -> None:
        """创建收藏夹。"""
        cols = self._store.collections()
        cols.setdefault(name, [])
        self._store.save_collections(cols)

    def add_to_collection(self, name: str, question_id: int) -> None:
        """把好题加入收藏夹（题目须已是好题）。"""
        if not self.is_premium(question_id):
            raise NotPremiumError(f"题目 {question_id} 不是好题，无法加入收藏夹。")
        cols = self._store.collections()
        cols.setdefault(name, [])
        if question_id not in cols[name]:
            cols[name].append(question_id)
        self._store.save_collections(cols)

    def list_collection(self, name: str) -> list[int]:
        """收藏夹中的题目 id。"""
        return self._store.collections().get(name, [])

    def list_collections(self) -> list[str]:
        """所有收藏夹名。"""
        return list(self._store.collections().keys())
