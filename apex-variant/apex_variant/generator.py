"""变式题生成器：错因分析 → 三重闭环 → 去重 → 质量分级 → 入库 → 推荐。

对外的主入口。把错因分析、多智能体闭环、去重、质量评估串成完整流程，并负责变式题
库的持久化与管理。耗时的 AI 生成可通过 :meth:`submit_generation_job` 经 apex-jobqueue
异步执行。
"""

from __future__ import annotations

import json
from typing import Any

from apex_db import Database
from apex_db.crud import questions as questions_crud
from apex_db.crud import reviews as reviews_crud
from apex_db.models import Question
from apex_deepseek import DeepSeekClient
from apex_jobqueue import submit_job
from apex_logger import get_logger

from .dedup import dedup_candidates, is_duplicate
from .error_analyzer import analyze_error_cause
from .models import (
    ErrorCause,
    GenerationResult,
    VariantCandidate,
    VariantGrade,
    VariantQuality,
)
from .multi_agent import MultiAgentPipeline, Solver
from .quality_check import check_variant_quality

_logger = get_logger("apex.variant")

# system_config 键前缀（可变元数据不改 schema，统一存 system_config）。
_META_PREFIX = "variant:meta:"
_PRACTICE_PREFIX = "variant:practiced:"


class VariantGenerator:
    """高质量变式题多重审核引擎。"""

    def __init__(
        self,
        db: Database,
        *,
        client: DeepSeekClient | None = None,
        solver: Solver | None = None,
    ) -> None:
        """
        Args:
            db: 数据库。
            client: 可选 DeepSeek 客户端；无则全程本地兜底。
            solver: 可选求解器；默认 SymPySolver。
        """
        self.db = db
        self._client = client
        self._pipeline = MultiAgentPipeline(client=client, solver=solver)

    # ---- 生成 ----

    def generate_variants(
        self,
        question_id: int,
        *,
        error_type: str | None = None,
        user_answer: str = "",
        count: int = 3,
        max_rounds: int = 2,
        dedup_threshold: float = 0.7,
        persist: bool = True,
    ) -> GenerationResult:
        """为指定题目生成靶向变式题。

        Args:
            question_id: 原题 id。
            error_type: 已知错误类型中文名（可选；不给则尝试本地诊断）。
            user_answer: 用户作答（用于本地诊断错因）。
            count: 期望合格成品数量。
            max_rounds: 三重闭环最大重生轮数。
            dedup_threshold: 与原题去重的相似度阈值。
            persist: 是否把合格变式入库。

        Returns:
            :class:`GenerationResult`。

        Raises:
            RecordNotFoundError: 原题不存在。
        """
        original = questions_crud.require(self.db, question_id)
        cause = analyze_error_cause(
            original.content,
            error_type=error_type,
            user_answer=user_answer,
            correct_answer=original.answer,
        )
        return self._run(original, cause, count, max_rounds, dedup_threshold, persist)

    def generate_for_cause(
        self,
        original: Question,
        cause: ErrorCause,
        *,
        count: int = 3,
        max_rounds: int = 2,
        dedup_threshold: float = 0.7,
        persist: bool = True,
    ) -> GenerationResult:
        """已知错因时直接生成（跳过错因分析）。"""
        return self._run(original, cause, count, max_rounds, dedup_threshold, persist)

    def _run(
        self,
        original: Question,
        cause: ErrorCause,
        count: int,
        max_rounds: int,
        dedup_threshold: float,
        persist: bool,
    ) -> GenerationResult:
        passed, rejected, stats = self._pipeline.run(
            original.content, cause, count=count, max_rounds=max_rounds
        )

        # 1) 与原题去重。
        non_dup: list[VariantCandidate] = []
        for cand in passed:
            if is_duplicate(
                original.content,
                cand.content,
                original_answer=original.answer,
                variant_answer=cand.answer,
                threshold=dedup_threshold,
            ):
                rejected.append(cand)
            else:
                non_dup.append(cand)

        # 2) 候选之间互相去重。
        kept, dropped = dedup_candidates(non_dup, threshold=dedup_threshold)
        rejected.extend(dropped)
        stats.deduped = len(kept)

        # 3) 质量评估 + 丢弃差题。
        accepted: list[VariantCandidate] = []
        qualities: list[VariantQuality] = []
        for cand in kept:
            quality = check_variant_quality(original, cand, cand.variant_type)
            if quality.grade is VariantGrade.POOR or not quality.is_good_variant:
                rejected.append(cand)
                continue
            accepted.append(cand)
            qualities.append(quality)
        stats.accepted = len(accepted)

        result = GenerationResult(
            original_id=original.id,
            error_cause=cause,
            variants=accepted,
            qualities=qualities,
            rejected=rejected,
            stats=stats,
        )

        if persist and accepted:
            result.persisted_ids = self._persist(original, accepted, qualities)
        return result

    # ---- 持久化 ----

    def _persist(
        self,
        original: Question,
        variants: list[VariantCandidate],
        qualities: list[VariantQuality],
    ) -> list[int]:
        """把合格变式入库（source=variant，关联 parent_id），元数据存 system_config。"""
        ids: list[int] = []
        for cand, quality in zip(variants, qualities, strict=True):
            vid = questions_crud.create(
                self.db,
                Question(
                    content=cand.content,
                    answer=cand.answer,
                    category=original.category,
                    sub_category=original.sub_category,
                    difficulty=cand.difficulty,
                    source="variant",
                    parent_id=original.id,
                ),
            )
            self._save_meta(vid, original.id, cand, quality)
            ids.append(vid)
        _logger.info("题目 %s 入库 %d 道变式题", original.id, len(ids))
        return ids

    def _save_meta(
        self,
        variant_id: int,
        original_id: int | None,
        cand: VariantCandidate,
        quality: VariantQuality,
    ) -> None:
        meta = {
            "original_id": original_id,
            "variant_type": cand.variant_type.value,
            "trap": cand.trap,
            "solution_method": cand.solution_method,
            "knowledge_points": cand.knowledge_points,
            "source": cand.source,
            "similarity": quality.similarity_score,
            "difficulty_delta": quality.difficulty_delta,
            "grade": quality.grade.value,
        }
        reviews_crud.set_config(
            self.db, f"{_META_PREFIX}{variant_id}", json.dumps(meta, ensure_ascii=False)
        )

    # ---- 变式题库管理 ----

    def get_variants(self, question_id: int) -> list[Question]:
        """列出某道原题的全部变式题。"""
        return questions_crud.list_variants(self.db, question_id)

    def get_variant_meta(self, variant_id: int) -> dict[str, Any]:
        """读取变式题的元数据（变式类型、陷阱、难度差、质量等级等）。"""
        raw = reviews_crud.get_config(self.db, f"{_META_PREFIX}{variant_id}")
        return json.loads(raw) if raw else {}

    def record_practiced(self, variant_id: int) -> int:
        """记录用户做过该变式题，返回累计次数。"""
        key = f"{_PRACTICE_PREFIX}{variant_id}"
        current = int(reviews_crud.get_config(self.db, key, "0") or "0")
        current += 1
        reviews_crud.set_config(self.db, key, str(current))
        return current

    def practiced_count(self, variant_id: int) -> int:
        """返回某变式题被练习的累计次数。"""
        return int(reviews_crud.get_config(self.db, f"{_PRACTICE_PREFIX}{variant_id}", "0") or "0")

    def recommend_variants(
        self,
        *,
        knowledge_point: str | None = None,
        category: str | None = None,
        limit: int = 5,
    ) -> list[Question]:
        """按薄弱点推荐变式题（未练习过的优先、难度由易到难）。

        Args:
            knowledge_point: 目标知识点（匹配元数据中的 knowledge_points）。
            category: 目标分类（匹配题目 category）。
            limit: 返回数量上限。

        Returns:
            推荐的变式题列表。
        """
        rows = self.db.query_all(
            "SELECT * FROM questions WHERE source = 'variant' ORDER BY difficulty ASC, id ASC"
        )
        variants = [questions_crud.get(self.db, int(r["id"])) for r in rows]
        variants = [q for q in variants if q is not None]

        def _match(q: Question) -> bool:
            if category and q.category != category:
                return False
            if knowledge_point:
                meta = self.get_variant_meta(q.id) if q.id else {}
                kps = meta.get("knowledge_points", [])
                if knowledge_point not in kps and knowledge_point not in q.content:
                    return False
            return True

        matched = [q for q in variants if _match(q)]
        # 未练习过的优先。
        matched.sort(key=lambda q: (self.practiced_count(q.id) if q.id else 0, q.difficulty))
        return matched[:limit]

    # ---- 异步执行 ----

    def submit_generation_job(
        self,
        question_id: int,
        *,
        error_type: str | None = None,
        user_answer: str = "",
        count: int = 3,
        max_rounds: int = 2,
    ) -> str:
        """把变式生成提交到 apex-jobqueue 异步执行，立即返回 job_id。

        Args:
            question_id: 原题 id。
            error_type / user_answer / count / max_rounds: 同 :meth:`generate_variants`。

        Returns:
            job_id（用 ``apex_jobqueue.get_job`` 轮询结果）。
        """

        def _task(progress_callback: Any = None) -> dict[str, Any]:
            if progress_callback:
                progress_callback(10, "分析错因并生成候选...")
            result = self.generate_variants(
                question_id,
                error_type=error_type,
                user_answer=user_answer,
                count=count,
                max_rounds=max_rounds,
            )
            if progress_callback:
                progress_callback(100, f"完成，合格 {result.count} 道")
            return {
                "original_id": result.original_id,
                "count": result.count,
                "persisted_ids": result.persisted_ids,
                "stats": result.stats.to_dict(),
            }

        return submit_job("variant_generate", _task)
