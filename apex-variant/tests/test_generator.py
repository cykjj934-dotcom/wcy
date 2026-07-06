"""apex-variant 生成器 / 多智能体闭环 / 错因分析 / 策略测试。"""

from __future__ import annotations

import pytest

from apex_db import Database
from apex_db.crud import questions as questions_crud
from apex_db.exceptions import RecordNotFoundError

from apex_variant import (
    ErrorCause,
    GenerationError,
    MultiAgentPipeline,
    StrategyNotFoundError,
    SymPySolver,
    VariantCandidate,
    VariantGenerator,
    VariantGrade,
    VariantType,
    analyze_error_cause,
    get_strategy,
    local_generate,
    map_error_to_variant_type,
)


# ---------------------------------------------------------------------------
# 错因分析
# ---------------------------------------------------------------------------
class TestErrorAnalyzer:
    @pytest.mark.parametrize(
        "error_type,expected",
        [
            ("定义域错误", VariantType.DOMAIN_TRAP),
            ("公式记错", VariantType.FORMULA_SCENE),
            ("计算错误", VariantType.COMPUTE_COMPLEXITY),
            ("概念混淆", VariantType.CONCEPT_ANGLE),
            ("方法选择不当", VariantType.METHOD_SWITCH),
            ("分类讨论不全", VariantType.CLASSIFICATION_DIM),
            ("粗心", VariantType.COMPUTE_COMPLEXITY),
        ],
    )
    def test_map_error_to_variant_type(self, error_type: str, expected: VariantType) -> None:
        assert map_error_to_variant_type(error_type) is expected

    def test_unknown_defaults_to_concept(self) -> None:
        assert map_error_to_variant_type("外星错误") is VariantType.CONCEPT_ANGLE

    def test_analyze_with_explicit_type(self) -> None:
        cause = analyze_error_cause("求定义域", error_type="定义域错误", knowledge_points=["定义域"])
        assert cause.variant_type is VariantType.DOMAIN_TRAP
        assert cause.confidence >= 0.8
        assert cause.knowledge_points == ["定义域"]

    def test_analyze_local_diagnosis(self) -> None:
        # 不给 error_type，用用户答案 vs 正确答案做本地诊断。
        cause = analyze_error_cause("求导数", user_answer="x**2", correct_answer="x**2 + C")
        assert cause.error_type != ""
        assert isinstance(cause.variant_type, VariantType)

    def test_analyze_no_signal_is_unknown(self) -> None:
        cause = analyze_error_cause("某题")
        assert cause.error_type == "未知错误"
        assert cause.variant_type is VariantType.CONCEPT_ANGLE


# ---------------------------------------------------------------------------
# 策略
# ---------------------------------------------------------------------------
class TestStrategies:
    def test_get_strategy(self) -> None:
        s = get_strategy(VariantType.DOMAIN_TRAP)
        assert s.name == "定义域陷阱形式变换"
        assert s.local_generator is not None

    def test_all_types_have_strategy(self) -> None:
        for vt in VariantType:
            assert get_strategy(vt).local_generator is not None

    def test_local_generate_fills_count(self) -> None:
        cause = ErrorCause(error_type="计算错误", variant_type=VariantType.COMPUTE_COMPLEXITY)
        cands = local_generate(cause, "原题", 3)
        assert len(cands) == 3
        assert all(c.source == "local" for c in cands)

    def test_get_strategy_unknown_raises(self) -> None:
        with pytest.raises(StrategyNotFoundError):
            get_strategy("不存在的类型")  # type: ignore[arg-type]

    @pytest.mark.parametrize("vt", list(VariantType))
    def test_local_generate_every_type(self, vt: VariantType) -> None:
        cause = ErrorCause(error_type="x", variant_type=vt, knowledge_points=["kp"])
        cands = local_generate(cause, "原题文本", 2)
        assert len(cands) >= 1
        assert all(c.variant_type is vt for c in cands)
        assert all(c.content and c.source == "local" for c in cands)


# ---------------------------------------------------------------------------
# SymPy 求解器
# ---------------------------------------------------------------------------
class TestSymPySolver:
    def setup_method(self) -> None:
        self.solver = SymPySolver()

    def test_empty_content(self) -> None:
        check = self.solver.solve(VariantCandidate(content=""))
        assert not check.solvable and not check.passed

    def test_solvable_equation_correct_answer(self) -> None:
        check = self.solver.solve(
            VariantCandidate(content="解方程 x^2 - 2x - 3 = 0", answer="3")
        )
        assert check.solvable and check.answer_correct is True and check.passed

    def test_equation_wrong_concrete_answer_falsified(self) -> None:
        check = self.solver.solve(
            VariantCandidate(content="解方程 x^2 - 2x - 3 = 0", answer="5")
        )
        assert check.answer_correct is False and not check.passed

    def test_no_real_solution_rejected(self) -> None:
        check = self.solver.solve(VariantCandidate(content="解方程 x^2 + 1 = 0", answer=""))
        assert not check.solvable and not check.passed

    def test_interval_answer_not_falsified(self) -> None:
        # 区间答案无法整体解析 → 不证伪。
        check = self.solver.solve(
            VariantCandidate(content="解方程 x^2 - 2x - 3 = 0", answer="[3, -1]")
        )
        assert check.answer_correct is not False and check.passed

    def test_structural_valid_text_problem(self) -> None:
        check = self.solver.solve(
            VariantCandidate(content=r"求 y = \sqrt{x - 1} 的定义域", answer="x>=1")
        )
        assert check.solvable and check.passed

    def test_pure_text_with_answer(self) -> None:
        check = self.solver.solve(
            VariantCandidate(content="判断该命题真假", answer="真")
        )
        assert check.solvable and check.passed

    def test_identity_relation(self) -> None:
        # 含未知数但两边恒等（化简后无自由符号）→ 走恒等式自洽分支。
        check = self.solver.solve(VariantCandidate(content="证明 x + 1 = x + 1", answer=""))
        assert check.consistent and check.method == "identity"


# ---------------------------------------------------------------------------
# 多智能体闭环（本地）
# ---------------------------------------------------------------------------
class TestMultiAgentLocal:
    def test_local_pipeline_produces_variants(self) -> None:
        pipe = MultiAgentPipeline()
        cause = ErrorCause(
            error_type="定义域错误",
            variant_type=VariantType.DOMAIN_TRAP,
            knowledge_points=["定义域"],
        )
        passed, rejected, stats = pipe.run("求 y=log2(x^2-2x-3) 的定义域", cause, count=2)
        assert len(passed) >= 1
        assert stats.generated > 0
        assert all(c.polished for c in passed)

    def test_verify_delegates_to_solver(self) -> None:
        pipe = MultiAgentPipeline()
        check = pipe.verify(VariantCandidate(content="解方程 x - 1 = 0", answer="1"))
        assert check.solvable

    def test_polish_marks_local(self) -> None:
        pipe = MultiAgentPipeline()
        out = pipe.polish(VariantCandidate(content="题", answer="x"))
        assert out.polished is True


# ---------------------------------------------------------------------------
# 多智能体闭环（AI）
# ---------------------------------------------------------------------------
class TestMultiAgentAI:
    def test_ai_generate(self, make_client, variant_payload) -> None:
        client = make_client([variant_payload])
        pipe = MultiAgentPipeline(client=client)
        cause = ErrorCause(error_type="定义域错误", variant_type=VariantType.DOMAIN_TRAP)
        cands = pipe.generate("求定义域", cause, 2)
        assert len(cands) == 2
        assert all(c.source == "ai" for c in cands)

    def test_ai_generate_falls_back_on_error(self, make_client) -> None:
        # AI 返回空数组 → 触发 GenerationError → 回退本地。
        client = make_client([[]])
        pipe = MultiAgentPipeline(client=client)
        cause = ErrorCause(error_type="计算错误", variant_type=VariantType.COMPUTE_COMPLEXITY)
        cands = pipe.generate("原题", cause, 2)
        assert len(cands) >= 1
        assert all(c.source == "local" for c in cands)

    def test_ai_generate_raises_when_no_content(self, make_client) -> None:
        client = make_client([[{"answer": "x"}]])  # 无 content 字段
        pipe = MultiAgentPipeline(client=client)
        cause = ErrorCause(error_type="计算错误", variant_type=VariantType.COMPUTE_COMPLEXITY)
        with pytest.raises(GenerationError):
            pipe._ai_generate("原题", cause, 2)

    def test_ai_polish(self, make_client) -> None:
        polished = {"content": "润色后的题", "answer": "y", "difficulty": 0.7,
                    "trap": "新陷阱", "solution_method": "新方法"}
        client = make_client([polished])
        pipe = MultiAgentPipeline(client=client)
        out = pipe.polish(VariantCandidate(content="原题", answer="x"))
        assert out.content == "润色后的题" and out.polished


# ---------------------------------------------------------------------------
# 生成器（端到端）
# ---------------------------------------------------------------------------
class TestVariantGenerator:
    def test_generate_local_persists(self, db: Database, original_id: int) -> None:
        gen = VariantGenerator(db)
        result = gen.generate_variants(original_id, error_type="定义域错误", count=2)
        assert result.count >= 1
        assert result.persisted_ids
        # 入库的变式可被查询。
        variants = gen.get_variants(original_id)
        assert len(variants) == result.count
        assert all(q.source == "variant" and q.parent_id == original_id for q in variants)

    def test_generate_records_quality(self, db: Database, original_id: int) -> None:
        gen = VariantGenerator(db)
        result = gen.generate_variants(original_id, error_type="定义域错误", count=2)
        assert len(result.qualities) == result.count
        assert all(q.grade is not VariantGrade.POOR for q in result.qualities)

    def test_meta_persisted(self, db: Database, original_id: int) -> None:
        gen = VariantGenerator(db)
        result = gen.generate_variants(original_id, error_type="定义域错误", count=1)
        meta = gen.get_variant_meta(result.persisted_ids[0])
        assert meta["variant_type"] == VariantType.DOMAIN_TRAP.value
        assert meta["original_id"] == original_id
        assert "grade" in meta

    def test_no_persist(self, db: Database, original_id: int) -> None:
        gen = VariantGenerator(db)
        result = gen.generate_variants(original_id, error_type="定义域错误", count=2, persist=False)
        assert result.persisted_ids == []
        assert gen.get_variants(original_id) == []

    def test_missing_question_raises(self, db: Database) -> None:
        gen = VariantGenerator(db)
        with pytest.raises(RecordNotFoundError):
            gen.generate_variants(9999, error_type="计算错误")

    def test_ai_path(self, db: Database, original_id: int, make_client, variant_payload) -> None:
        # AI 生成 + 本地打磨（polish 无额外响应 → DeepSeekError → 保留候选）。
        client = make_client([variant_payload])
        gen = VariantGenerator(db, client=client)
        result = gen.generate_variants(original_id, error_type="定义域错误", count=2)
        assert result.count >= 1

    def test_record_and_count_practiced(self, db: Database, original_id: int) -> None:
        gen = VariantGenerator(db)
        result = gen.generate_variants(original_id, error_type="定义域错误", count=1)
        vid = result.persisted_ids[0]
        assert gen.practiced_count(vid) == 0
        assert gen.record_practiced(vid) == 1
        assert gen.record_practiced(vid) == 2
        assert gen.practiced_count(vid) == 2

    def test_recommend_variants(self, db: Database, original_id: int) -> None:
        gen = VariantGenerator(db)
        gen.generate_variants(original_id, error_type="定义域错误", count=2)
        recs = gen.recommend_variants(category="函数", limit=5)
        assert len(recs) >= 1
        # 练习过的排在后面。
        gen.record_practiced(recs[0].id)
        recs2 = gen.recommend_variants(category="函数", limit=5)
        assert recs2[-1].id == recs[0].id or len(recs2) == 1

    def test_recommend_by_knowledge_point(self, db: Database, original_id: int) -> None:
        gen = VariantGenerator(db)
        gen.generate_variants(original_id, error_type="定义域错误", count=2)
        recs = gen.recommend_variants(knowledge_point="定义域", limit=5)
        assert isinstance(recs, list)

    def test_generate_for_cause(self, db: Database, original_id: int) -> None:
        gen = VariantGenerator(db)
        original = questions_crud.require(db, original_id)
        cause = ErrorCause(error_type="计算错误", variant_type=VariantType.COMPUTE_COMPLEXITY)
        result = gen.generate_for_cause(original, cause, count=2, persist=False)
        assert result.error_cause.variant_type is VariantType.COMPUTE_COMPLEXITY

    def test_submit_generation_job(self, db: Database, original_id: int, job_manager) -> None:
        import time

        gen = VariantGenerator(db)
        job_id = gen.submit_generation_job(original_id, error_type="定义域错误", count=1)
        assert isinstance(job_id, str)
        # 等待后台任务完成（任务库与业务库分离，poll 安全）。
        for _ in range(200):
            job = job_manager.get_job(job_id)
            if job and job.status.is_terminal:
                break
            time.sleep(0.05)
        job = job_manager.get_job(job_id)
        assert job is not None
        assert job.status.value == "completed"
        assert job.result_data["count"] >= 1
