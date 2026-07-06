"""互动答辩核心（两轮）。

把单向打分升级为双向学术答辩：

1. 第 1 轮：用户讲解 → AI 分析找薄弱点 → 生成 1-3 个追问。
2. 第 2 轮：用户回答追问 → AI 综合五维评分 → 结构化反馈 → 记录 → 解锁等级成就。

所有耗时 AI 评估可经 :meth:`submit_evaluation_job` 异步执行。
"""

from __future__ import annotations

from typing import Any

from apex_db import Database
from apex_db.crud import questions as questions_crud
from apex_deepseek import DeepSeekClient, Problem
from apex_jobqueue import submit_job
from apex_logger import get_logger

from .exceptions import EmptyExplanationError, VivaStateError
from .feedback import build_feedback
from .models import FeynmanFeedback, ProbeQuestion, VivaSession, VivaState
from .questioner import generate_probes
from .recorder import FeynmanRecorder
from .scoring import score_explanation

_logger = get_logger("apex.feynman")


class InteractiveViva:
    """两轮互动式费曼答辩。"""

    def __init__(
        self,
        db: Database | None = None,
        *,
        client: DeepSeekClient | None = None,
        recorder: FeynmanRecorder | None = None,
    ) -> None:
        """
        Args:
            db: 数据库（按题开启、记录追踪用）；可为 None。
            client: 可选 DeepSeek 客户端；无则本地兜底。
            recorder: 可注入记录器；缺省在有 db 时自动创建。
        """
        self.db = db
        self._client = client
        self._recorder = recorder or (FeynmanRecorder(db) if db is not None else None)

    def start(self, problem: Problem, *, question_id: int | None = None) -> VivaSession:
        """开启一场答辩会话。"""
        return VivaSession(problem=problem, question_id=question_id, state=VivaState.EXPLAINING)

    def begin_from_question(self, question_id: int) -> VivaSession:
        """从数据库按题目 id 开启答辩。

        Raises:
            RecordNotFoundError: 题目不存在。
            VivaStateError: 未配置数据库。
        """
        if self.db is None:
            raise VivaStateError(
                "未配置数据库，无法按 id 开启答辩。修复建议：构造时传入 db，或用 start(problem)。"
            )
        q = questions_crud.require(self.db, question_id)
        knowledge_points = [kp for kp in (q.category, q.sub_category) if kp]
        problem = Problem(
            content=q.content,
            answer=q.answer,
            knowledge_points=knowledge_points,
            difficulty=q.difficulty,
            category=q.category,
        )
        return self.start(problem, question_id=question_id)

    def submit_explanation(
        self, session: VivaSession, explanation: str, *, max_probes: int = 3
    ) -> list[ProbeQuestion]:
        """第 1 轮：提交讲解，返回针对薄弱点的追问。

        Args:
            session: 答辩会话。
            explanation: 用户的费曼式讲解。
            max_probes: 最多追问数（1-3）。

        Returns:
            追问列表。

        Raises:
            VivaStateError: 当前不在讲解阶段。
            EmptyExplanationError: 讲解为空。
        """
        if session.state is not VivaState.EXPLAINING:
            raise VivaStateError(
                f"当前状态为 {session.state.value}，不能提交讲解。"
                "修复建议：用 start() 开启新会话。"
            )
        if not explanation.strip():
            raise EmptyExplanationError("讲解内容为空，无法评分。修复建议：用自己的话讲一遍解题思路。")
        session.explanation = explanation
        session.probes = generate_probes(
            session.problem, explanation, max_probes=max_probes, client=self._client
        )
        session.state = VivaState.PROBING
        return session.probes

    def submit_probe_answers(
        self, session: VivaSession, answers: list[str]
    ) -> FeynmanFeedback:
        """第 2 轮：回答追问，返回综合评分与结构化反馈。

        Args:
            session: 答辩会话。
            answers: 对各追问的回答。

        Returns:
            :class:`FeynmanFeedback`。

        Raises:
            VivaStateError: 当前不在追问阶段。
        """
        if session.state is not VivaState.PROBING:
            raise VivaStateError(
                f"当前状态为 {session.state.value}，不能提交追问回答。"
                "修复建议：先 submit_explanation() 进入追问阶段。"
            )
        session.probe_answers = list(answers or [])
        feedback = self._evaluate(session)
        session.feedback = feedback
        session.state = VivaState.COMPLETED
        if self._recorder is not None:
            self._recorder.record(session.question_id, feedback)
        return feedback

    def run_full(
        self,
        problem: Problem,
        explanation: str,
        probe_answers: list[str] | None = None,
        *,
        question_id: int | None = None,
        max_probes: int = 3,
    ) -> VivaSession:
        """一次性跑完两轮答辩（便捷方法）。"""
        session = self.start(problem, question_id=question_id)
        self.submit_explanation(session, explanation, max_probes=max_probes)
        self.submit_probe_answers(session, probe_answers or [])
        return session

    def submit_evaluation_job(
        self,
        problem: Problem,
        explanation: str,
        probe_answers: list[str] | None = None,
        *,
        question_id: int | None = None,
        max_probes: int = 3,
    ) -> str:
        """把整场答辩评估提交到 apex-jobqueue 异步执行，返回 job_id。"""

        def _task(progress_callback: Any = None) -> dict[str, Any]:
            if progress_callback:
                progress_callback(20, "生成追问与评分中...")
            session = self.run_full(
                problem,
                explanation,
                probe_answers,
                question_id=question_id,
                max_probes=max_probes,
            )
            assert session.feedback is not None
            if progress_callback:
                progress_callback(100, f"完成：{session.feedback.grade.value}")
            return {
                "total": session.feedback.total,
                "grade": session.feedback.grade.value,
                "xp": session.feedback.xp,
                "scores": session.feedback.score.to_dict(),
            }

        return submit_job("feynman_viva", _task)

    # ---- 内部 ----

    def _evaluate(self, session: VivaSession) -> FeynmanFeedback:
        score = score_explanation(
            session.problem,
            session.explanation,
            session.probe_answers,
            client=self._client,
        )
        return build_feedback(
            score, session.problem, session.explanation, client=self._client
        )
