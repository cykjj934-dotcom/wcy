"""apex-feynman 互动答辩 / 记录追踪 / 辅助工具测试。"""

from __future__ import annotations

import pytest
from apex_db import Database
from apex_db.exceptions import RecordNotFoundError
from apex_deepseek import Problem

from apex_feynman import (
    EmptyExplanationError,
    ExplanationDraft,
    FeynmanRecorder,
    FiveDimScore,
    InteractiveViva,
    VivaState,
    VivaStateError,
    build_feedback,
    build_outline,
    extract_formulas,
    insert_formula,
    parse_outline,
    voice_to_text,
    wrap_latex,
)
from apex_feynman.exceptions import FeynmanError


# ---------------------------------------------------------------------------
# 两轮答辩
# ---------------------------------------------------------------------------
class TestVivaFlow:
    def test_full_two_round(self, problem: Problem, good_explanation: str) -> None:
        viva = InteractiveViva()
        session = viva.start(problem)
        assert session.state is VivaState.EXPLAINING
        probes = viva.submit_explanation(session, good_explanation)
        assert session.state is VivaState.PROBING
        assert 1 <= len(probes) <= 3
        feedback = viva.submit_probe_answers(session, ["前提是符号不变", "本质是恒成立取最值"])
        assert session.state is VivaState.COMPLETED
        assert feedback.total > 0
        assert session.feedback is feedback

    def test_run_full(self, problem: Problem, good_explanation: str) -> None:
        viva = InteractiveViva()
        session = viva.run_full(problem, good_explanation, ["回答一", "回答二"])
        assert session.state.is_terminal
        assert session.feedback is not None

    def test_empty_explanation_raises(self, problem: Problem) -> None:
        viva = InteractiveViva()
        session = viva.start(problem)
        with pytest.raises(EmptyExplanationError):
            viva.submit_explanation(session, "   ")

    def test_probe_before_explanation_raises(self, problem: Problem) -> None:
        viva = InteractiveViva()
        session = viva.start(problem)
        with pytest.raises(VivaStateError):
            viva.submit_probe_answers(session, ["答"])

    def test_double_explanation_raises(self, problem: Problem, good_explanation: str) -> None:
        viva = InteractiveViva()
        session = viva.start(problem)
        viva.submit_explanation(session, good_explanation)
        with pytest.raises(VivaStateError):
            viva.submit_explanation(session, good_explanation)

    def test_ai_full_flow(self, problem: Problem, make_client) -> None:
        probes = [{"probe_type": "本质追问", "question": "为什么？"}]
        scores = {"accuracy": 18, "completeness": 18, "clarity": 18, "conciseness": 18, "depth": 18}
        feedback = {"strengths": ["好"], "weaknesses": ["补前提"], "supplements": [], "suggestions": ["多想"]}
        client = make_client([probes, scores, feedback])
        viva = InteractiveViva(client=client)
        session = viva.run_full(problem, "我的讲解", ["我的回答"])
        assert session.feedback.grade.value == "费曼大师"  # 18*5 = 90 → 大师
        assert session.feedback.total == 90.0


class TestVivaFromQuestion:
    def test_begin_from_question(self, db: Database, question_id: int, good_explanation: str) -> None:
        viva = InteractiveViva(db)
        session = viva.begin_from_question(question_id)
        assert session.question_id == question_id
        assert "分离参数" in session.problem.knowledge_points
        viva.submit_explanation(session, good_explanation)
        feedback = viva.submit_probe_answers(session, ["答"])
        # 记录已写入。
        assert FeynmanRecorder(db).count() == 1
        assert feedback.total > 0

    def test_missing_question_raises(self, db: Database) -> None:
        viva = InteractiveViva(db)
        with pytest.raises(RecordNotFoundError):
            viva.begin_from_question(9999)

    def test_no_db_begin_from_question_raises(self) -> None:
        viva = InteractiveViva()
        with pytest.raises(VivaStateError):
            viva.begin_from_question(1)


class TestEvaluationJob:
    def test_submit_evaluation_job(
        self, db: Database, problem: Problem, good_explanation: str, job_manager
    ) -> None:
        import time

        viva = InteractiveViva(db)
        job_id = viva.submit_evaluation_job(problem, good_explanation, ["答一", "答二"])
        for _ in range(200):
            job = job_manager.get_job(job_id)
            if job and job.status.is_terminal:
                break
            time.sleep(0.05)
        job = job_manager.get_job(job_id)
        assert job.status.value == "completed"
        assert "grade" in job.result_data


# ---------------------------------------------------------------------------
# 记录追踪
# ---------------------------------------------------------------------------
class TestRecorder:
    def _fb(self, total_dims: tuple[float, ...]):
        score = FiveDimScore(*total_dims)
        return build_feedback(score, Problem(content="q"), "讲解")

    def test_record_and_get(self, db: Database) -> None:
        rec = FeynmanRecorder(db, clock=lambda: "2026-06-22T00:00:00")
        rec.record(1, self._fb((18, 18, 18, 18, 18)))
        rec.record(1, self._fb((10, 10, 10, 10, 10)))
        records = rec.get_records()
        assert len(records) == 2
        assert records[0].created_at == "2026-06-22T00:00:00"

    def test_filter_by_question(self, db: Database) -> None:
        rec = FeynmanRecorder(db)
        rec.record(1, self._fb((18, 18, 18, 18, 18)))
        rec.record(2, self._fb((10, 10, 10, 10, 10)))
        assert len(rec.get_records(question_id=1)) == 1

    def test_score_trend(self, db: Database) -> None:
        rec = FeynmanRecorder(db, clock=lambda: "T")
        rec.record(1, self._fb((18, 18, 18, 18, 18)))
        trend = rec.score_trend()
        assert trend == [("T", 90.0)]

    def test_dimension_averages_and_weak(self, db: Database) -> None:
        rec = FeynmanRecorder(db)
        rec.record(1, self._fb((20, 5, 20, 20, 6)))  # 完整性/深度低
        rec.record(1, self._fb((20, 7, 20, 20, 8)))
        avgs = rec.dimension_averages()
        assert avgs["完整性"] == 6.0
        weak = rec.weak_dimensions(limit=2)
        assert set(weak) == {"完整性", "深度理解"}

    def test_weak_dimensions_empty(self, db: Database) -> None:
        assert FeynmanRecorder(db).weak_dimensions() == []

    def test_total_xp(self, db: Database) -> None:
        rec = FeynmanRecorder(db)
        rec.record(1, self._fb((20, 20, 20, 20, 20)))  # 大师 xp 60
        rec.record(1, self._fb((12, 12, 12, 12, 12)))  # 60 → 初步 xp 20
        assert rec.total_xp() == 80.0

    def test_radar_data_from_feedback(self, db: Database) -> None:
        fb = self._fb((18, 16, 14, 12, 10))
        data = FeynmanRecorder.radar_data(fb)
        assert data["准确性"] == 18 and data["深度理解"] == 10

    def test_radar_data_from_record(self, db: Database) -> None:
        rec = FeynmanRecorder(db)
        record = rec.record(1, self._fb((18, 16, 14, 12, 10)))
        data = FeynmanRecorder.radar_data(record)
        assert data["完整性"] == 16

    def test_corrupt_config_returns_empty(self, db: Database) -> None:
        from apex_db.crud import reviews as reviews_crud

        reviews_crud.set_config(db, "feynman:records", "not-json")
        assert FeynmanRecorder(db).get_records() == []


# ---------------------------------------------------------------------------
# 辅助工具
# ---------------------------------------------------------------------------
class TestTools:
    def test_build_outline(self) -> None:
        assert build_outline(["先讲条件", "再讲方法"]) == "1. 先讲条件\n2. 再讲方法"

    def test_build_outline_skips_blank(self) -> None:
        assert build_outline(["a", "  ", "b"]) == "1. a\n2. b"

    def test_parse_outline(self) -> None:
        assert parse_outline("1. 条件\n2、方法\n- 检验") == ["条件", "方法", "检验"]

    def test_wrap_latex(self) -> None:
        assert wrap_latex("a>0") == "$a>0$"
        assert wrap_latex("$x$") == "$x$"
        assert wrap_latex("") == ""

    def test_insert_formula_placeholder(self) -> None:
        assert insert_formula("当 [公式] 时", "a>0") == "当 $a>0$ 时"

    def test_insert_formula_append(self) -> None:
        assert insert_formula("结论成立", "a>0") == "结论成立 $a>0$"

    def test_insert_empty_formula(self) -> None:
        assert insert_formula("文本", "") == "文本"

    def test_extract_formulas(self) -> None:
        assert extract_formulas("由 $a>0$ 和 $b<1$ 得") == ["a>0", "b<1"]

    def test_explanation_draft_compose(self) -> None:
        draft = ExplanationDraft(outline=["条件", "方法"], body="详细讲解", formulas=["a>0"])
        out = draft.compose()
        assert "1. 条件" in out and "详细讲解" in out and "$a>0$" in out

    def test_empty_draft(self) -> None:
        assert ExplanationDraft().compose() == ""

    def test_voice_to_text_requires_transcriber(self) -> None:
        with pytest.raises(FeynmanError):
            voice_to_text(b"audio", None)

    def test_voice_to_text_with_transcriber(self) -> None:
        class Echo:
            def transcribe(self, audio: bytes) -> str:
                return "识别文本"

        assert voice_to_text(b"audio", Echo()) == "识别文本"
