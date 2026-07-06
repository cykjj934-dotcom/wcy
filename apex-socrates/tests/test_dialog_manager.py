"""apex-socrates 对话状态机 / 导师 / 卡壳兜底 / UI 测试。"""

from __future__ import annotations

import pytest

from apex_db import Database
from apex_db.crud import attempts as attempts_crud
from apex_db.exceptions import RecordNotFoundError
from apex_deepseek import Problem

from apex_socrates import (
    DialogClosedError,
    DialogManager,
    DialogState,
    SessionNotStartedError,
    SocraticTutor,
    format_session_markdown,
    format_turn_markdown,
    typewriter_chunks,
)
from apex_socrates.dialog_manager import DialogManager as DM


@pytest.fixture()
def tutor(db: Database) -> SocraticTutor:
    return SocraticTutor(db)


class TestCorrectFlow:
    def test_correct_finishes(self, tutor: SocraticTutor, problem: Problem) -> None:
        session = tutor.begin(problem)
        resp = tutor.respond(session, "2x")
        assert resp.is_correct
        assert resp.state is DialogState.CORRECT
        assert resp.finished and session.finished

    def test_correct_streak_suggests_harder(self, db: Database, problem: Problem) -> None:
        mgr = DialogManager(db)
        session = mgr.start(problem)
        session.correct_streak = 2  # 模拟此前连对
        resp = mgr.submit(session, "2x")
        assert resp.difficulty_suggestion == "提升"
        assert "挑战" in resp.message

    def test_submit_after_finish_raises(self, tutor: SocraticTutor, problem: Problem) -> None:
        session = tutor.begin(problem)
        tutor.respond(session, "2x")
        with pytest.raises(DialogClosedError):
            tutor.respond(session, "2x")


class TestWrongFlowLadder:
    def test_five_wrong_then_answer(self, tutor: SocraticTutor, problem: Problem) -> None:
        session = tutor.begin(problem, max_rounds=5)
        levels = []
        states = []
        for _ in range(6):
            if session.finished:
                break
            resp = tutor.respond(session, "x")
            levels.append(resp.hint.level if resp.hint else None)
            states.append(resp.state)
        assert levels == [1, 2, 3, 4, 5, 6]
        assert states[4] is DialogState.REVEALED_REASONING
        assert states[5] is DialogState.REVEALED_ANSWER
        assert session.stuck and session.finished

    def test_hint_levels_escalate(self, tutor: SocraticTutor, problem: Problem) -> None:
        session = tutor.begin(problem)
        r1 = tutor.respond(session, "x")
        r2 = tutor.respond(session, "x")
        assert r2.hint.level > r1.hint.level

    def test_wrong_count_increments(self, tutor: SocraticTutor, problem: Problem) -> None:
        session = tutor.begin(problem)
        tutor.respond(session, "x")
        tutor.respond(session, "x")
        assert session.wrong_count == 2


class TestStuckMistakeBook:
    def test_stuck_added_to_mistake_book(self, db: Database, question_id: int) -> None:
        tutor = SocraticTutor(db)
        session = tutor.begin_from_question(question_id, max_rounds=5)
        for _ in range(6):
            if session.finished:
                break
            tutor.respond(session, "999")  # 一直错
        assert session.stuck
        # 错题本：应有一条 is_correct=False 的 attempt。
        attempts = attempts_crud.list_for_question(db, question_id)
        assert any(not a.is_correct for a in attempts)
        # 优先复习标记。
        assert SocraticTutor.is_stuck_question(db, question_id) is True

    def test_no_db_skips_persistence(self, problem: Problem) -> None:
        tutor = SocraticTutor()  # 无 db
        session = tutor.begin(problem, question_id=1)
        for _ in range(6):
            if session.finished:
                break
            tutor.respond(session, "999")
        assert session.stuck  # 仍标记，但不入库（不抛错）

    def test_is_stuck_false_by_default(self, db: Database, question_id: int) -> None:
        assert DM.is_stuck_question(db, question_id) is False


class TestCognitiveAnchor:
    def test_anchor_updated_each_turn(self, tutor: SocraticTutor, problem: Problem) -> None:
        session = tutor.begin(problem)
        tutor.respond(session, "我用了求导但不会了")
        # 锚定记录了已尝试方法与卡壳点。
        assert "求导" in session.anchor.attempted_methods
        assert session.anchor.hint_level >= 1

    def test_anchor_strategy_tracked(self, tutor: SocraticTutor, problem: Problem) -> None:
        session = tutor.begin(problem)
        tutor.respond(session, "x")
        assert session.anchor.current_strategy != ""

    def test_turns_recorded(self, tutor: SocraticTutor, problem: Problem) -> None:
        session = tutor.begin(problem)
        tutor.respond(session, "x")
        tutor.respond(session, "x")
        assert session.round_count == 2
        assert session.turns[0].round_index == 1


class TestTutorFromQuestion:
    def test_begin_from_question(self, db: Database, question_id: int) -> None:
        tutor = SocraticTutor(db)
        session = tutor.begin_from_question(question_id)
        assert session.question_id == question_id
        assert session.problem.content
        assert "导数" in session.problem.knowledge_points

    def test_missing_question_raises(self, db: Database) -> None:
        tutor = SocraticTutor(db)
        with pytest.raises(RecordNotFoundError):
            tutor.begin_from_question(9999)

    def test_no_db_begin_from_question_raises(self, problem: Problem) -> None:
        tutor = SocraticTutor()
        with pytest.raises(SessionNotStartedError):
            tutor.begin_from_question(1)


class TestAIDialog:
    def test_ai_hint_in_dialog(self, db: Database, problem: Problem, make_client) -> None:
        # AI 用于错误分类（代数题本地即可判定）与提示生成。
        client = make_client(["再想想导数的定义，Δy/Δx 当 Δx→0？"])
        tutor = SocraticTutor(db, client=client)
        session = tutor.begin(problem)
        resp = tutor.respond(session, "x")  # 本地判定为计算/公式错
        assert resp.hint is not None
        assert resp.hint.source in ("ai", "local")


class TestUIComponents:
    def test_typewriter_chunks(self) -> None:
        assert list(typewriter_chunks("abcd", size=2)) == ["ab", "abcd"]

    def test_typewriter_chunks_size_floor(self) -> None:
        assert list(typewriter_chunks("ab", size=0)) == ["a", "ab"]

    def test_typewriter_empty(self) -> None:
        assert list(typewriter_chunks("")) == []

    def test_format_turn_markdown(self, tutor: SocraticTutor, problem: Problem) -> None:
        session = tutor.begin(problem)
        tutor.respond(session, "x")
        md = format_turn_markdown(session.turns[0])
        assert "第 1 轮" in md and "💡" in md

    def test_format_session_markdown(self, tutor: SocraticTutor, problem: Problem) -> None:
        session = tutor.begin(problem)
        tutor.respond(session, "x")
        md = format_session_markdown(session)
        assert problem.content in md

    def test_format_correct_turn(self, tutor: SocraticTutor, problem: Problem) -> None:
        session = tutor.begin(problem)
        tutor.respond(session, "2x")
        md = format_turn_markdown(session.turns[0])
        assert "🧑" in md
