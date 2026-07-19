"""apex-adaptive 测试（v7.0：HO-DINA 认知诊断）。"""

from __future__ import annotations

from apex_adaptive.cognitive_diagnosis import HODINAEngine, params_for_type


class TestHigherOrderAbility:
    """高阶能力 θ（IRT 在线牛顿步）。"""

    def test_correct_raises_theta(self):
        m = HODINAEngine(theta=0.0)
        m.record(0.5, True, None)
        assert m.theta > 0.0

    def test_wrong_lowers_theta(self):
        m = HODINAEngine(theta=0.0)
        m.record(0.5, False, None)
        assert m.theta < 0.0

    def test_step_shrinks_with_information(self):
        m = HODINAEngine(theta=0.0)
        before = m.theta
        m.record(0.5, True, None)
        first = abs(m.theta - before)
        for _ in range(30):
            m.record(0.5, True, None)
        before = m.theta
        m.record(0.5, True, None)
        late = abs(m.theta - before)
        assert late < first  # 累积信息越多，单步越小（收敛）

    def test_standard_error_decreases(self):
        m = HODINAEngine(theta=0.0)
        se0 = m.standard_error
        for _ in range(20):
            m.record(0.5, True, None)
        assert m.standard_error < se0

    def test_theta_clamped(self):
        m = HODINAEngine(theta=0.0)
        for _ in range(200):
            m.record(0.95, True, None)
        assert m.theta <= 4.0

    def test_from_dict_legacy_estimates_info(self):
        m = HODINAEngine.from_dict({"theta": 1.0, "total_questions": 10})
        assert m.theta == 1.0 and m.total_questions == 10
        assert m.theta_info > 1.0  # 按答题数估算

    def test_is_too_easy(self):
        strong = HODINAEngine(theta=2.0)
        assert strong.is_too_easy(0.3) is True
        assert strong.is_too_easy(0.95) is False


class TestDINAMastery:
    """DINA 合取门 + 逐技能掌握概率更新。"""

    def test_correct_raises_mastery(self):
        m = HODINAEngine(theta=0.0)
        upd = m.record(0.5, True, [1], "fill")
        assert upd[1] > m.prior_mastery() - 0.3 and upd[1] > 0.3

    def test_wrong_lowers_mastery(self):
        m = HODINAEngine(theta=0.0)
        m.mastery[1] = 0.7
        upd = m.record(0.5, False, [1], "fill")
        assert upd[1] < 0.7

    def test_choice_guess_dampens_gain(self):
        """选择题猜测率高，答对带来的掌握度增幅应小于填空题。"""
        fill = HODINAEngine(theta=0.0); fill.mastery[1] = 0.3
        choice = HODINAEngine(theta=0.0); choice.mastery[1] = 0.3
        f = fill.record(0.5, True, [1], "fill")[1]
        c = choice.record(0.5, True, [1], "single_choice")[1]
        assert c < f

    def test_multi_skill_conjunctive_blame(self):
        """答错时：已掌握的技能少背锅，薄弱技能掌握度下降更多。"""
        m = HODINAEngine(theta=0.0)
        m.mastery[1] = 0.9   # 已掌握
        m.mastery[2] = 0.4   # 薄弱
        upd = m.record(0.6, False, [1, 2], "fill")
        drop1 = 0.9 - upd[1]
        drop2 = 0.4 - upd[2]
        assert drop2 > drop1  # 薄弱技能背更多锅

    def test_cold_start_from_theta(self):
        """未见过的技能用 θ 先验冷启动，而非固定 0.3。"""
        strong = HODINAEngine(theta=2.0)
        weak = HODINAEngine(theta=-2.0)
        assert strong.get_mastery(99) > weak.get_mastery(99)

    def test_type_param_aliases(self):
        assert params_for_type("single_choice")["guess"] == params_for_type("choice")["guess"]
        assert params_for_type("multi_choice")["guess"] == params_for_type("multiple")["guess"]
        assert params_for_type("unknown")["guess"] == 0.10


class TestAdaptiveEngineChain:
    """AdaptiveEngine 全链路回归——防止「引擎静默崩溃、掌握度全程不更新」。"""

    def _make_db(self, tmp_path):
        from apex_db import Database
        db = Database(tmp_path / "chain.db")
        db.initialize()
        db.execute(
            "INSERT INTO knowledge_points (code, name, domain, module, topic, created_at) "
            "VALUES ('KP-T-1', '测试点', '函数', 'function', '单调性', datetime('now'))",
        )
        return db, int(db.query_one("SELECT id FROM knowledge_points")["id"])

    def test_record_answer_insert_then_update(self, tmp_path):
        """同一知识点连答两题：INSERT 与 UPDATE 分支都必须真实落库。"""
        from apex_adaptive import AdaptiveEngine
        db, kp = self._make_db(tmp_path)
        r1 = AdaptiveEngine(db).record_answer(
            question_difficulty=0.6, correct=True,
            knowledge_ids=[kp], question_type="single_choice")
        assert kp in r1["mastery_updates"]
        r2 = AdaptiveEngine(db).record_answer(
            question_difficulty=0.6, correct=False,
            knowledge_ids=[kp], question_type="single_choice")
        assert r2["mastery_updates"][kp] < r1["mastery_updates"][kp]
        row = db.query_one(
            "SELECT p_mastered FROM user_knowledge_states WHERE knowledge_point_id = ?", (kp,))
        assert row is not None
        assert abs(float(row["p_mastered"]) - r2["mastery_updates"][kp]) < 1e-9

    def test_theta_persists_across_instances(self, tmp_path):
        from apex_adaptive import AdaptiveEngine
        db, kp = self._make_db(tmp_path)
        AdaptiveEngine(db).record_answer(0.6, True, [kp])
        engine2 = AdaptiveEngine(db)
        assert engine2.model.total_questions == 1
        assert engine2.theta > 0.0

    def test_get_recommendation_works(self, tmp_path):
        from apex_adaptive import AdaptiveEngine
        db, kp = self._make_db(tmp_path)
        AdaptiveEngine(db).record_answer(0.6, True, [kp])
        rec = AdaptiveEngine(db).get_recommendation()
        assert "theta" in rec and "recommended_difficulty" in rec
        assert "theta_se" in rec

    def test_multi_skill_persists_all(self, tmp_path):
        """多知识点题：所有关联知识点的掌握度都要落库（HO-DINA 单题多技能）。"""
        from apex_adaptive import AdaptiveEngine
        db, kp = self._make_db(tmp_path)
        db.execute(
            "INSERT INTO knowledge_points (code, name, domain, module, topic, created_at) "
            "VALUES ('KP-T-2', '测试点2', '函数', 'function', '奇偶性', datetime('now'))")
        kp2 = int(db.query_one("SELECT id FROM knowledge_points WHERE code='KP-T-2'")["id"])
        r = AdaptiveEngine(db).record_answer(0.6, True, [kp, kp2], "fill")
        assert kp in r["mastery_updates"] and kp2 in r["mastery_updates"]
        rows = db.query_all(
            "SELECT knowledge_point_id FROM user_knowledge_states "
            "WHERE knowledge_point_id IN (?, ?)", (kp, kp2))
        assert len(rows) == 2
