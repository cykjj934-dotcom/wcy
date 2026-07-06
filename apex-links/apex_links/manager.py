"""双向链接管理。

底层复用 apex-db 的 links 表（单行有向存储）。反向链接无需额外存储：A→B
一条记录即可从两端可见——查询某题的 ``incoming`` 链接就是它的反向链接。
对有方向语义的类型（进阶/基础），反向展示时自动翻转类型。
"""

from __future__ import annotations

from dataclasses import dataclass

from apex_db import Database
from apex_db.crud import links as links_crud
from apex_db.models import Link

from .exceptions import DuplicateLinkError, LinkNotFoundError, SelfLinkError
from .strength import compute_strength_from_db
from .types import LinkType, all_link_types, coerce_link_type, inverse_type


@dataclass(slots=True)
class LinkView:
    """从某道题视角看到的一条链接。"""

    link_id: int
    this_id: int  # 当前题
    other_id: int  # 关联题
    link_type: str  # 展示类型（反向链接已翻转方向语义）
    strength: float
    description: str
    direction: str  # outgoing / incoming
    is_auto: bool


class LinkManager:
    """题目双向链接管理器。"""

    def __init__(self, db: Database) -> None:
        self._db = db

    def add_link(
        self,
        from_id: int,
        to_id: int,
        link_type: str | LinkType,
        *,
        strength: float | None = None,
        description: str = "",
        is_auto: bool = False,
    ) -> Link:
        """添加一条链接（自动维护反向可见性）。

        Args:
            from_id: 源题目 id。
            to_id: 目标题目 id。
            link_type: 链接类型（中文名或 LinkType）。
            strength: 链接强度 0-1；为 None 时：自动链接按相似度计算，手动链接默认 0.5。
            description: 链接描述。
            is_auto: 是否自动生成的链接。

        Returns:
            创建的 :class:`Link`。

        Raises:
            SelfLinkError: from 与 to 相同。
            DuplicateLinkError: 相同 from/to/type 已存在。
            InvalidLinkTypeError: 链接类型非法。
        """
        if from_id == to_id:
            raise SelfLinkError("不能把题目链接到自身。修复建议：检查 from/to 是否相同。")
        lt = coerce_link_type(link_type)
        if links_crud.exists(self._db, from_id, to_id, lt.value):
            raise DuplicateLinkError(
                f"链接已存在：{from_id} →[{lt.value}]→ {to_id}。"
            )
        if strength is None:
            strength = (
                compute_strength_from_db(self._db, from_id, to_id).total
                if is_auto
                else 0.5
            )
        link_id = links_crud.create(
            self._db, from_id, to_id, lt.value,
            strength=max(0.0, min(1.0, strength)), description=description, is_auto=is_auto,
        )
        return links_crud.get(self._db, link_id)  # type: ignore[return-value]

    def remove_link(self, link_id: int) -> bool:
        """删除链接（反向链接随之消失）。"""
        return links_crud.delete(self._db, link_id)

    def get_link(self, link_id: int) -> Link:
        """按 id 获取链接。"""
        link = links_crud.get(self._db, link_id)
        if link is None:
            raise LinkNotFoundError(f"链接不存在：id={link_id}。")
        return link

    def get_links(self, question_id: int, direction: str = "both") -> list[LinkView]:
        """获取某题的链接。

        Args:
            question_id: 题目 id。
            direction: ``outgoing`` / ``incoming`` / ``both``。

        Returns:
            :class:`LinkView` 列表（incoming 即反向链接，类型已按方向翻转）。

        Raises:
            ValueError: direction 取值非法。
        """
        if direction not in ("outgoing", "incoming", "both"):
            raise ValueError("direction 必须是 outgoing / incoming / both。")

        views: list[LinkView] = []
        if direction in ("outgoing", "both"):
            rows = self._db.query_all(
                "SELECT * FROM links WHERE from_question_id = ?", (question_id,)
            )
            for r in rows:
                views.append(LinkView(
                    link_id=r["id"], this_id=question_id, other_id=r["to_question_id"],
                    link_type=r["link_type"], strength=float(r["strength"]),
                    description=r["description"], direction="outgoing",
                    is_auto=bool(r["is_auto"]),
                ))
        if direction in ("incoming", "both"):
            rows = self._db.query_all(
                "SELECT * FROM links WHERE to_question_id = ?", (question_id,)
            )
            for r in rows:
                disp = inverse_type(coerce_link_type(r["link_type"])).value
                views.append(LinkView(
                    link_id=r["id"], this_id=question_id, other_id=r["from_question_id"],
                    link_type=disp, strength=float(r["strength"]),
                    description=r["description"], direction="incoming",
                    is_auto=bool(r["is_auto"]),
                ))
        views.sort(key=lambda v: v.strength, reverse=True)
        return views

    def update_link_strength(self, link_id: int, new_strength: float) -> bool:
        """更新链接强度（钳制到 0-1）。"""
        self.get_link(link_id)  # 不存在则抛 LinkNotFoundError
        return links_crud.update(
            self._db, link_id, strength=max(0.0, min(1.0, new_strength))
        )

    def get_link_types(self) -> list[str]:
        """返回所有可用链接类型。"""
        return all_link_types()

    def neighbors(self, question_id: int) -> list[int]:
        """返回与某题直接相连的所有题目 id（去重）。"""
        ids = {v.other_id for v in self.get_links(question_id, "both")}
        return sorted(ids)

    def degree(self, question_id: int) -> int:
        """某题的连接度（出 + 入）。"""
        return links_crud.degree(self._db, question_id)
