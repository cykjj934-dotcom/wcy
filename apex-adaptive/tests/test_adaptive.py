"""apex-adaptive IRT + BKT 测试。"""

from __future__ import annotations

from apex_adaptive.irt import IRTEngine
from apex_adaptive.bkt import BKTEngine


class TestIRTEngine:
    """IRT 能力估计测试。"""

    def test_predict_correct_even(self):
        """能力=难度时答对概率接近0.5。"""
        irt = IRTEngine(theta=0.0)
        p = irt.predict_correct(0.0)
        assert 0.45 < p < 0.55

    def test_predict_correct_easy(self):
        """能力远高难度时答对概率高。"""
        irt = IRTEngine(theta=2.0)
        p = irt.predict_correct(-1.0)
        assert p > 0.9

    def test_predict_correct_hard(self):
        """能力远低难度时答对概率低。"""
        irt = IRTEngine(theta=-2.0)
        p = irt.predict_correct(1.0)
        assert p < 0.1

    def test_update_correct(self):
        """答对后能力值应上升。"""
        irt = IRTEngine(theta=0.0)
        old_theta = irt.theta
        irt.update(difficulty=0.0, correct=True)
        assert irt.theta > old_theta

    def test_update_wrong(self):
        """答错后能力值应下降。"""
        irt = IRTEngine(theta=0.0)
        old_theta = irt.theta
        irt.update(difficulty=0.0, correct=False)
        assert irt.theta < old_theta

    def test_is_too_easy(self):
        """能力值远高于难度时判定太简单。"""
        irt = IRTEngine(theta=2.0)
        assert irt.is_too_easy(difficulty=-2.0)

    def test_not_too_easy(self):
        """能力值接近难度时不算太简单。"""
        irt = IRTEngine(theta=0.0)
        assert not irt.is_too_easy(difficulty=0.0)

    def test_recommended_difficulty(self):
        """推荐难度应略高于当前能力。"""
        irt = IRTEngine(theta=0.5)
        rec = irt.recommended_difficulty()
        assert rec > 0.5

    def test_clamp_theta(self):
        """能力值应被钳制在[-3, 3]。"""
        irt = IRTEngine(theta=5.0)
        assert irt.theta <= 3.0
        irt2 = IRTEngine(theta=-5.0)
        assert irt2.theta >= -3.0

    def test_serialize(self):
        """序列化往返。"""
        irt = IRTEngine(theta=1.5)
        irt.update(0.5, True)
        data = irt.to_dict()
        irt2 = IRTEngine.from_dict(data)
        assert abs(irt2.theta - irt.theta) < 0.01
        assert irt2.total_questions == irt.total_questions


class TestBKTEngine:
    """BKT 知识追踪测试。"""

    def test_init_values(self):
        """初始值在合理范围。"""
        bkt = BKTEngine()
        assert 0 < bkt.p_mastered < 1

    def test_update_correct(self):
        """答对后掌握概率上升。"""
        bkt = BKTEngine(p_init=0.3)
        old_p = bkt.p_mastered
        bkt.update(correct=True)
        assert bkt.p_mastered > old_p

    def test_update_wrong(self):
        """答错后掌握概率下降。"""
        bkt = BKTEngine(p_init=0.7)
        old_p = bkt.p_mastered
        bkt.update(correct=False)
        assert bkt.p_mastered < old_p

    def test_is_mastered(self):
        """掌握概率超阈值时应判定为已掌握。"""
        bkt = BKTEngine(p_init=0.9)
        assert bkt.is_mastered()

    def test_not_mastered(self):
        """掌握概率不足时不应判定为已掌握。"""
        bkt = BKTEngine(p_init=0.3)
        assert not bkt.is_mastered()

    def test_converges_with_repeated_correct(self):
        """连续答对应趋近掌握。"""
        bkt = BKTEngine(p_init=0.3)
        for _ in range(20):
            bkt.update(correct=True)
        assert bkt.is_mastered()

    def test_accuracy_tracking(self):
        """正确率追踪。"""
        bkt = BKTEngine(p_init=0.5)
        bkt.update(True)
        bkt.update(True)
        bkt.update(False)
        assert bkt.attempts == 3
        assert abs(bkt.accuracy - 2 / 3) < 0.01

    def test_serialize(self):
        """序列化往返。"""
        bkt = BKTEngine(p_init=0.5)
        bkt.update(True)
        bkt.update(False)
        data = bkt.to_dict()
        bkt2 = BKTEngine.from_dict(data)
        assert abs(bkt2.p_mastered - bkt.p_mastered) < 0.01
        assert bkt2.attempts == bkt.attempts
