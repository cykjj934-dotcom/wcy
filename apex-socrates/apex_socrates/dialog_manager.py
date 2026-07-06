"""引导对话管理：多轮对话的状态机与流程控制。

实现规格中的对话状态机与卡壳兜底机制：

- 第 1-4 次错：依次给 Level 1-4 提示（方向/方法/步骤/关键）
- 第 5 次错：给完整解题思路（不直接给答案）
- 第 6 次错：给完整答案与解析，标记为「卡壳题」自动加入错题本，优先复习

每轮自动更新认知锚定，保证多轮对话逻辑连贯、AI 不「失忆」。
"""

from __future__ import annotations

from apex_db import Database
from apex_db.crud import attempts as attempts_crud
from apex_db.crud import reviews as reviews_crud
from apex_db.models import Attempt
from apex_deepseek import AnchorExtractor, DeepSeekClient, Problem
from apex_logger import get_logger
from apex_mistakes import MistakeStore, MistakeType

from .error_analyzer import analyze_error_type
from .exceptions import DialogClosedError
from .hint_levels import build_hint
from .models import (
    DialogSession,
    DialogState,
    DialogTurn,
    ErrorAnalysis,
    Hint,
    HintKind,
    SocraticErrorType,
    TutorResponse,
)
from .scaffolding import decide_scaffold

_logger = get_logger("apex.socrates")

# 卡壳题优先复习标记键前缀。
_STUCK_PREFIX = "socratic:stuck:"

# 苏格拉底错误类型 → 错题本错误类型。
_TO_MISTAKE_TYPE: dict[SocraticErrorType, MistakeType] = {
    SocraticErrorType.CALCULATION_SLIP: MistakeType.CALCULATION,
    SocraticErrorType.FORMULA_ERROR: MistakeType.CONCEPT,
    SocraticErrorType.CONCEPT_CONFUSION: MistakeType.CONCEPT,
    SocraticErrorType.METHOD_IMPROPER: MistakeType.METHOD,
    SocraticErrorType.NO_IDEA: MistakeType.METHOD,
    SocraticErrorType.UNKNOWN: MistakeType.UNKNOWN,
}

_PRAISE = "太棒了，完全正确！你的思路很清晰。"


class DialogManager:
    """苏格拉底引导对话的状态机管理器。"""

    def __init__(
        self,
        db: Database | None = None,
        *,
        client: DeepSeekClient | None = None,
    ) -> None:
        """
        Args:
            db: 数据库（用于卡壳题入库；为 None 时跳过持久化）。
            client: 可选 DeepSeek 客户端（错误识别与提示生成）。
        """
        self._db = db
        self._client = client
        self._anchor = AnchorExtractor()

    def start(
        self,
        problem: Problem,
        *,
        question_id: int | None = None,
        standard_solution: str = "",
        max_rounds: int = 5,
    ) -> DialogSession:
        """开始一道题的引导会话。

        Args:
            problem: 题目。
            question_id: 数据库题目 id（卡壳入库用）。
            standard_solution: 标准解析；缺省用 ``problem.answer``。
            max_rounds: 引导轮数上限（默认 5；第 6 次给答案）。

        Returns:
            新的 :class:`DialogSession`。
        """
        return DialogSession(
            problem=problem,
            question_id=question_id,
            standard_solution=standard_solution or problem.answer,
            max_rounds=max_rounds,
        )

    def submit(
        self,
        session: DialogSession,
        user_answer: str,
        user_steps: list[str] | None = None,
    ) -> TutorResponse:
        """处理一次作答提交，推进状态机并返回导师回应。

        Args:
            session: 当前会话。
            user_answer: 用户答案。
            user_steps: 用户推导步骤（逐行，可选）。

        Returns:
            :class:`TutorResponse`。

        Raises:
            DialogClosedError: 会话已结束仍提交。
        """
        if session.finished:
            raise DialogClosedError(
                "本题引导已结束（已答对或已给出完整答案）。"
                "修复建议：调用 start() 开启新题，或读取 session 历史。"
            )

        analysis = analyze_error_type(
            session.problem,
            user_answer,
            user_steps,
            session.standard_solution,
            client=self._client,
        )

        if analysis.is_correct:
            return self._handle_correct(session, user_answer, analysis)
        return self._handle_wrong(session, user_answer, analysis)

    # ---- 分支处理 ----

    def _handle_correct(
        self, session: DialogSession, user_answer: str, analysis: ErrorAnalysis
    ) -> TutorResponse:
        session.correct_streak += 1
        decision = decide_scaffold(
            analysis,
            wrong_count=session.wrong_count,
            correct_streak=session.correct_streak,
            max_rounds=session.max_rounds,
        )
        session.state = DialogState.CORRECT
        session.finished = True
        message = _PRAISE
        if decision.difficulty_suggestion == "提升":
            message += " 连续答对，给你来道更难的挑战吧！"
        self._record_turn(session, user_answer, analysis, None, message)
        self._update_anchor(session, user_answer, message, hint_level=1)
        return TutorResponse(
            state=session.state,
            message=message,
            is_correct=True,
            finished=True,
            wrong_count=session.wrong_count,
            error_analysis=analysis,
            difficulty_suggestion=decision.difficulty_suggestion,
            anchor=session.anchor,
        )

    def _handle_wrong(
        self, session: DialogSession, user_answer: str, analysis: ErrorAnalysis
    ) -> TutorResponse:
        session.correct_streak = 0
        session.wrong_count += 1
        decision = decide_scaffold(
            analysis,
            wrong_count=session.wrong_count,
            correct_streak=0,
            max_rounds=session.max_rounds,
        )
        hint = build_hint(
            decision.hint_level,
            session.problem,
            analysis,
            session.anchor,
            client=self._client,
            standard_solution=session.standard_solution,
        )

        if decision.give_full_answer:
            session.state = DialogState.REVEALED_ANSWER
            session.stuck = True
            session.finished = True
            self._mark_stuck(session, analysis, user_answer)
        elif hint.kind is HintKind.FULL_REASONING:
            session.state = DialogState.REVEALED_REASONING
        else:
            session.state = DialogState.GUIDING

        self._record_turn(session, user_answer, analysis, hint, hint.content)
        self._update_anchor(session, user_answer, hint.content, hint_level=hint.level)
        return TutorResponse(
            state=session.state,
            message=hint.content,
            is_correct=False,
            finished=session.finished,
            wrong_count=session.wrong_count,
            hint=hint,
            error_analysis=analysis,
            difficulty_suggestion=decision.difficulty_suggestion,
            anchor=session.anchor,
        )

    # ---- 内部：记录 / 锚定 / 卡壳入库 ----

    def _record_turn(
        self,
        session: DialogSession,
        user_answer: str,
        analysis: ErrorAnalysis,
        hint: Hint | None,
        ai_text: str,
    ) -> None:
        session.turns.append(
            DialogTurn(
                round_index=session.round_count + 1,
                user_input=user_answer,
                state=session.state,
                error_analysis=analysis,
                hint=hint,
                ai_text=ai_text,
            )
        )

    def _update_anchor(
        self, session: DialogSession, user_text: str, ai_text: str, *, hint_level: int
    ) -> None:
        self._anchor.extract(session.anchor, user_text, ai_text)
        session.anchor.hint_level = hint_level
        last = session.turns[-1] if session.turns else None
        if last and last.error_analysis is not None:
            session.anchor.current_strategy = last.error_analysis.suggested_strategy

    def _mark_stuck(
        self, session: DialogSession, analysis: ErrorAnalysis, user_answer: str
    ) -> None:
        """把卡壳题自动加入错题本并标记优先复习。"""
        if self._db is None or session.question_id is None:
            return
        mistake_type = _TO_MISTAKE_TYPE.get(analysis.error_type, MistakeType.UNKNOWN)
        try:
            attempts_crud.create(
                self._db,
                Attempt(
                    question_id=session.question_id,
                    is_correct=False,
                    user_answer=user_answer,
                    review_type="重学",
                    thought_process="苏格拉底引导多轮未通过（卡壳题）",
                    mistake_type=mistake_type.value,
                ),
            )
            MistakeStore(self._db).set_type_override(session.question_id, mistake_type)
            reviews_crud.set_config(self._db, f"{_STUCK_PREFIX}{session.question_id}", "1")
            _logger.info("题目 %s 卡壳，已加入错题本并标记优先复习", session.question_id)
        except Exception as exc:  # noqa: BLE001 - 入库失败不应中断引导
            _logger.warning("卡壳题入库失败：%s", exc)

    @staticmethod
    def is_stuck_question(db: Database, question_id: int) -> bool:
        """查询某题是否被标记为卡壳题（优先复习）。"""
        return reviews_crud.get_config(db, f"{_STUCK_PREFIX}{question_id}") == "1"
