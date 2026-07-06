"""apex-feynman 追问生成测试。"""

from __future__ import annotations

from apex_deepseek import Problem

from apex_feynman import ProbeType, generate_probes, local_probes


class TestLocalProbes:
    def test_generates_probes(self, problem: Problem) -> None:
        probes = local_probes(problem, "就是把参数移过去求最值", max_probes=3)
        assert 1 <= len(probes) <= 3
        assert all(p.source == "local" for p in probes)
        assert all(p.question for p in probes)

    def test_uses_knowledge_point(self, problem: Problem) -> None:
        probes = local_probes(problem, "随便讲讲")
        assert any("分离参数" in p.question for p in probes)

    def test_shallow_explanation_gets_essence(self, problem: Problem) -> None:
        # 没提到本质/为什么 → 含本质追问。
        probes = local_probes(problem, "把参数移过去", max_probes=3)
        assert any(p.probe_type is ProbeType.ESSENCE for p in probes)

    def test_explanation_with_depth_skips_essence_first(self, problem: Problem) -> None:
        text = "本质是恒成立问题，前提条件是符号不变，可以推广到一般情形"
        probes = local_probes(problem, text, max_probes=3)
        # 深度/边界/推广都覆盖了 → 优先补细节/反例。
        assert probes[0].probe_type in (ProbeType.DETAIL, ProbeType.COUNTEREXAMPLE)

    def test_max_probes_one(self, problem: Problem) -> None:
        assert len(local_probes(problem, "讲解", max_probes=1)) == 1

    def test_fallback_category_when_no_kp(self) -> None:
        p = Problem(content="题", knowledge_points=[], category="导数")
        probes = local_probes(p, "讲解")
        assert any("导数" in pr.question for pr in probes)


class TestGenerateProbes:
    def test_local_path(self, problem: Problem) -> None:
        probes = generate_probes(problem, "把参数移过去")
        assert probes and all(p.source == "local" for p in probes)

    def test_max_probes_clamped(self, problem: Problem) -> None:
        assert len(generate_probes(problem, "讲解", max_probes=99)) <= 3
        assert len(generate_probes(problem, "讲解", max_probes=0)) >= 1

    def test_ai_probes(self, problem: Problem, make_client) -> None:
        payload = [
            {"probe_type": "边界条件追问", "question": "参数为0时还成立吗？", "target": "边界"},
            {"probe_type": "本质追问", "question": "为什么分离后能求最值？", "target": "本质"},
        ]
        client = make_client([payload])
        probes = generate_probes(problem, "讲解", max_probes=2, client=client)
        assert len(probes) == 2
        assert probes[0].source == "ai"
        assert probes[0].probe_type is ProbeType.BOUNDARY

    def test_ai_empty_falls_back_local(self, problem: Problem, make_client) -> None:
        client = make_client([[]])  # 空数组 → 回退本地
        probes = generate_probes(problem, "把参数移过去", client=client)
        assert probes and all(p.source == "local" for p in probes)

    def test_ai_invalid_items_skipped(self, problem: Problem, make_client) -> None:
        # 含无 question 的项 → 跳过；至少回退本地保证非空。
        client = make_client([[{"probe_type": "本质追问"}, "garbage"]])
        probes = generate_probes(problem, "把参数移过去", client=client)
        assert probes  # 非空（AI 无有效项 → 本地兜底）

    def test_ai_unknown_type_defaults_essence(self, problem: Problem, make_client) -> None:
        client = make_client([[{"probe_type": "未知类型", "question": "这是什么意思？"}]])
        probes = generate_probes(problem, "讲解", client=client)
        assert probes[0].probe_type is ProbeType.ESSENCE
