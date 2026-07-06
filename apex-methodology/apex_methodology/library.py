"""方法论库。

按分类组织方法论卡片，支持构建、持久化、查询、搜索与导出。卡片存于 ``system_config``
（键 ``methodology:card:<category>``，不改 schema），构建可经 apex-jobqueue 异步执行。
"""

from __future__ import annotations

import json

from apex_db import Database
from apex_db.crud import reviews as reviews_crud
from apex_deepseek import DeepSeekClient
from apex_jobqueue import submit_job
from apex_logger import get_logger

from .exceptions import MethodologyNotFoundError
from .extractor import extract_methodology
from .models import MethodologyCard

_logger = get_logger("apex.methodology")

_CARD_PREFIX = "methodology:card:"
_INDEX_KEY = "methodology:index"


class MethodologyLibrary:
    """方法论卡片库。"""

    def __init__(self, db: Database, *, client: DeepSeekClient | None = None) -> None:
        """
        Args:
            db: 数据库。
            client: 可选 DeepSeek 客户端（提炼时补充）。
        """
        self.db = db
        self._client = client

    def build_card(self, category: str) -> MethodologyCard:
        """提炼并构建某分类的方法论卡片（不持久化）。"""
        methodology = extract_methodology(self.db, category, client=self._client)
        return MethodologyCard(
            category=category, title=f"{category}解题方法论", methodology=methodology
        )

    def build_and_store(self, category: str) -> MethodologyCard:
        """构建并持久化方法论卡片。"""
        card = self.build_card(category)
        self.store_card(card)
        return card

    def store_card(self, card: MethodologyCard) -> None:
        """持久化一张卡片并更新索引。"""
        reviews_crud.set_config(
            self.db,
            f"{_CARD_PREFIX}{card.category}",
            json.dumps(card.to_dict(), ensure_ascii=False),
        )
        index = set(self._index())
        index.add(card.category)
        reviews_crud.set_config(self.db, _INDEX_KEY, json.dumps(sorted(index), ensure_ascii=False))
        _logger.info("方法论卡片入库：%s", card.category)

    def get_card(self, category: str) -> MethodologyCard:
        """读取某分类的方法论卡片。

        Raises:
            MethodologyNotFoundError: 卡片不存在。
        """
        raw = reviews_crud.get_config(self.db, f"{_CARD_PREFIX}{category}")
        if not raw:
            raise MethodologyNotFoundError(
                f"方法论卡片不存在：{category}。修复建议：先调用 build_and_store('{category}')。"
            )
        return MethodologyCard.from_dict(json.loads(raw))

    def list_categories(self) -> list[str]:
        """列出已有卡片的分类。"""
        return self._index()

    def list_cards(self) -> list[MethodologyCard]:
        """列出全部方法论卡片。"""
        return [self.get_card(c) for c in self._index()]

    def search(self, keyword: str) -> list[MethodologyCard]:
        """按关键词搜索卡片（匹配分类/方法名/题型/陷阱）。"""
        keyword = (keyword or "").strip()
        if not keyword:
            return []
        results: list[MethodologyCard] = []
        for card in self.list_cards():
            m = card.methodology
            haystack = " ".join(
                [card.category, card.title, *m.problem_types, *m.pitfalls]
                + [mu.name for mu in m.methods]
            )
            if keyword in haystack:
                results.append(card)
        return results

    def export_markdown(self, card: MethodologyCard) -> str:
        """把方法论卡片导出为 Markdown（📇 卡片模板）。"""
        m = card.methodology
        lines = [f"📇 方法论卡片：{card.title}", ""]
        lines.append("【适用场景】")
        lines.append("  " + ("、".join(m.problem_types) or "（待补充）"))
        lines.append("")
        lines.append("【常用方法】")
        for mu in m.methods[:6]:
            lines.append(f"  - {mu.name}（{mu.category.value}，使用 {mu.count} 次）")
        lines.append("")
        lines.append("【标准步骤】")
        lines.extend(f"  {i}. {s}" for i, s in enumerate(m.general_steps, 1))
        lines.append("")
        lines.append("【常见陷阱】")
        lines.extend(f"  ⚠️ {p}" for p in m.pitfalls)
        lines.append("")
        lines.append("【优化技巧】")
        lines.extend(f"  💡 {t}" for t in m.optimization_tips)
        if m.example_question_ids:
            lines.append("")
            lines.append("【经典例题】")
            lines.append("  题目 id：" + "、".join(str(i) for i in m.example_question_ids))
        return "\n".join(lines)

    def submit_build_job(self, category: str) -> str:
        """把卡片构建提交到 apex-jobqueue 异步执行，返回 job_id。"""

        def _task(progress_callback=None) -> dict:  # type: ignore[no-untyped-def]
            if progress_callback:
                progress_callback(20, f"提炼「{category}」方法论...")
            card = self.build_and_store(category)
            if progress_callback:
                progress_callback(100, "完成")
            return {"category": category, "methods": len(card.methodology.methods)}

        return submit_job("methodology_build", _task)

    def _index(self) -> list[str]:
        raw = reviews_crud.get_config(self.db, _INDEX_KEY)
        if not raw:
            return []
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            return []
        return list(data) if isinstance(data, list) else []
