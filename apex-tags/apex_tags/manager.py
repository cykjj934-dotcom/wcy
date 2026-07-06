"""标签管理：CRUD、关联、统计、批量操作、系统标签初始化。

底层直接操作 apex-db 的 ``tags`` 与 ``question_tags`` 表（均在事务内）。
``question_tags.tag_id`` 对 ``tags`` 有 ON DELETE CASCADE，因此删除标签会连带
删除其关联——为避免误删，删除时默认要求显式 ``delete_associations=True``。
"""

from __future__ import annotations

from apex_db import Database
from apex_db.models import Tag, from_row

from .exceptions import (
    DuplicateTagError,
    SystemTagProtectedError,
    TagError,
    TagNotFoundError,
)
from .models import TagStats
from .system_tags import SYSTEM_TAGS, is_system_tag


class TagManager:
    """标签管理器。"""

    def __init__(self, db: Database) -> None:
        self._db = db

    # ---- CRUD ----

    def create_tag(self, name: str, *, color: str | None = None, category: str | None = None) -> Tag:
        """创建标签。

        Args:
            name: 标签名（唯一）。
            color: 颜色，缺省灰色。
            category: 分组（保留参数，当前 schema 不持久化分组）。

        Returns:
            创建的 :class:`Tag`。

        Raises:
            DuplicateTagError: 同名标签已存在。
        """
        name = name.strip()
        if not name:
            raise TagError("标签名不能为空。")
        if self.find_by_name(name) is not None:
            raise DuplicateTagError(f"标签已存在：{name}。")
        with self._db.transaction() as conn:
            cur = conn.execute(
                "INSERT INTO tags (name, color) VALUES (?, ?)",
                (name, color or "#888888"),
            )
            tag_id = int(cur.lastrowid)
        return self.get_tag(tag_id)

    def get_tag(self, tag_id: int) -> Tag:
        """按 id 获取标签。"""
        row = self._db.query_one("SELECT * FROM tags WHERE id = ?", (tag_id,))
        if row is None:
            raise TagNotFoundError(f"标签不存在：id={tag_id}。")
        return from_row(Tag, row)  # type: ignore[return-value]

    def find_by_name(self, name: str) -> Tag | None:
        """按名称查找标签。"""
        row = self._db.query_one("SELECT * FROM tags WHERE name = ?", (name,))
        return from_row(Tag, row) if row else None

    def update_tag(self, tag_id: int, **changes: object) -> bool:
        """更新标签字段（name/color）。系统标签不可改名。"""
        tag = self.get_tag(tag_id)
        if "name" in changes and is_system_tag(tag.name) and changes["name"] != tag.name:
            raise SystemTagProtectedError(f"系统标签「{tag.name}」不可改名。")
        allowed = {k: v for k, v in changes.items() if k in ("name", "color")}
        if not allowed:
            return False
        if "name" in allowed:
            existing = self.find_by_name(str(allowed["name"]))
            if existing is not None and existing.id != tag_id:
                raise DuplicateTagError(f"标签已存在：{allowed['name']}。")
        assignments = ", ".join(f"{k} = ?" for k in allowed)
        with self._db.transaction() as conn:
            cur = conn.execute(
                f"UPDATE tags SET {assignments} WHERE id = ?", (*allowed.values(), tag_id)
            )
            return cur.rowcount > 0

    def delete_tag(self, tag_id: int, *, delete_associations: bool = False) -> int:
        """删除标签。

        系统标签不可删除。由于关联表对标签有级联删除约束，删除标签会一并删除
        其题目关联——为防止误删，当存在关联且 ``delete_associations=False`` 时拒绝。

        Args:
            tag_id: 标签 id。
            delete_associations: 是否允许在有关联的情况下删除（连带删除关联）。

        Returns:
            被删除的关联数量。

        Raises:
            SystemTagProtectedError: 系统标签。
            TagError: 有关联但未允许删除关联。
        """
        tag = self.get_tag(tag_id)
        if is_system_tag(tag.name):
            raise SystemTagProtectedError(f"系统标签「{tag.name}」不可删除。")
        assoc = self._db.query_one(
            "SELECT COUNT(*) AS n FROM question_tags WHERE tag_id = ?", (tag_id,)
        )
        assoc_count = int(assoc["n"]) if assoc else 0
        if assoc_count > 0 and not delete_associations:
            raise TagError(
                f"标签「{tag.name}」尚有 {assoc_count} 个题目关联。\n"
                f"修复建议：传 delete_associations=True 以连带删除，或先解除关联。"
            )
        with self._db.transaction() as conn:
            conn.execute("DELETE FROM tags WHERE id = ?", (tag_id,))  # 级联删关联
        return assoc_count

    def get_all_tags(self) -> list[Tag]:
        """返回所有标签（按 question_count 降序）。"""
        rows = self._db.query_all(
            "SELECT * FROM tags ORDER BY question_count DESC, name ASC"
        )
        return [t for t in (from_row(Tag, r) for r in rows) if t is not None]

    # ---- 关联 ----

    def add_tag_to_question(self, question_id: int, tag_id: int) -> bool:
        """给题目打标签（幂等），维护 question_count。返回是否新增。"""
        self.get_tag(tag_id)
        with self._db.transaction() as conn:
            cur = conn.execute(
                "INSERT OR IGNORE INTO question_tags (question_id, tag_id) VALUES (?, ?)",
                (question_id, tag_id),
            )
            if cur.rowcount > 0:
                conn.execute(
                    "UPDATE tags SET question_count = question_count + 1 WHERE id = ?",
                    (tag_id,),
                )
                return True
        return False

    def remove_tag_from_question(self, question_id: int, tag_id: int) -> bool:
        """移除题目的标签，维护 question_count。"""
        with self._db.transaction() as conn:
            cur = conn.execute(
                "DELETE FROM question_tags WHERE question_id = ? AND tag_id = ?",
                (question_id, tag_id),
            )
            if cur.rowcount > 0:
                conn.execute(
                    "UPDATE tags SET question_count = MAX(0, question_count - 1) WHERE id = ?",
                    (tag_id,),
                )
                return True
        return False

    def get_question_tags(self, question_id: int) -> list[Tag]:
        """获取某题的所有标签。"""
        rows = self._db.query_all(
            "SELECT t.* FROM tags t JOIN question_tags qt ON qt.tag_id = t.id "
            "WHERE qt.question_id = ? ORDER BY t.name",
            (question_id,),
        )
        return [t for t in (from_row(Tag, r) for r in rows) if t is not None]

    def get_tagged_question_ids(self, tag_id: int) -> list[int]:
        """获取打了某标签的所有题目 id。"""
        rows = self._db.query_all(
            "SELECT question_id FROM question_tags WHERE tag_id = ?", (tag_id,)
        )
        return [int(r["question_id"]) for r in rows]

    # ---- 批量 ----

    def add_tags_to_questions(self, question_ids: list[int], tag_ids: list[int]) -> int:
        """批量给多题打多标签，返回新增关联数。"""
        added = 0
        for qid in question_ids:
            for tid in tag_ids:
                if self.add_tag_to_question(qid, tid):
                    added += 1
        return added

    def remove_tags_from_questions(self, question_ids: list[int], tag_ids: list[int]) -> int:
        """批量移除，返回移除数。"""
        removed = 0
        for qid in question_ids:
            for tid in tag_ids:
                if self.remove_tag_from_question(qid, tid):
                    removed += 1
        return removed

    # ---- 统计 ----

    def get_tag_stats(self, tag_id: int) -> TagStats:
        """标签统计：题目数、平均正确率、平均难度。"""
        tag = self.get_tag(tag_id)
        row = self._db.query_one(
            "SELECT COUNT(*) AS n, "
            "AVG(CASE WHEN q.review_count > 0 "
            "THEN CAST(q.correct_count AS REAL)/q.review_count ELSE NULL END) AS rate, "
            "AVG(q.difficulty) AS diff "
            "FROM question_tags qt JOIN questions q ON q.id = qt.question_id "
            "WHERE qt.tag_id = ?",
            (tag_id,),
        )
        n = int(row["n"]) if row else 0
        rate = round(float(row["rate"]), 4) if row and row["rate"] is not None else 0.0
        diff = round(float(row["diff"]), 4) if row and row["diff"] is not None else 0.0
        return TagStats(tag_id, tag.name, n, rate, diff)

    # ---- 系统标签 ----

    def seed_system_tags(self) -> dict[str, int]:
        """初始化系统标签（幂等），返回 ``{名称: id}``。"""
        ids: dict[str, int] = {}
        for t in SYSTEM_TAGS:
            existing = self.find_by_name(t["name"])
            if existing is not None:
                ids[t["name"]] = existing.id  # type: ignore[assignment]
                continue
            with self._db.transaction() as conn:
                cur = conn.execute(
                    "INSERT INTO tags (name, color) VALUES (?, ?)",
                    (t["name"], t["color"]),
                )
                ids[t["name"]] = int(cur.lastrowid)
        return ids
