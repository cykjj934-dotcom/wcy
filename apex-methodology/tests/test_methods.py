"""apex-methodology 方法识别 / 频率 / 思维模型测试。"""

from __future__ import annotations

import pytest

from apex_db import Database

from apex_methodology import (
    METHOD_CATALOG,
    MethodCategory,
    UnknownMethodError,
    categorize_method,
    get_thinking_model,
    get_thinking_models,
    identify_methods,
    method_frequency,
    method_info,
    methods_for_question,
    recommend_thinking_models,
)


class TestIdentifyMethods:
    def test_classifier_methods(self) -> None:
        methods = identify_methods("利用分离参数并数形结合")
        assert "分离参数" in methods and "数形结合" in methods

    def test_extra_keywords(self) -> None:
        # 分类器未覆盖的补充关键词。
        assert "因式分解法" in identify_methods("先因式分解")
        assert "几何变换" in identify_methods("利用平移变换")

    def test_dedup_and_empty(self) -> None:
        assert identify_methods("") == []
        methods = identify_methods("数形结合，再数形结合")
        assert methods.count("数形结合") == 1


class TestCategorize:
    @pytest.mark.parametrize(
        "method,cat",
        [
            ("换元法", MethodCategory.ALGEBRA),
            ("数形结合", MethodCategory.GEOMETRY),
            ("反证法", MethodCategory.GENERAL),
            ("向量法", MethodCategory.GEOMETRY),
        ],
    )
    def test_categorize(self, method: str, cat: MethodCategory) -> None:
        assert categorize_method(method) is cat

    def test_unknown_defaults_general(self) -> None:
        assert categorize_method("外星方法") is MethodCategory.GENERAL

    def test_method_info(self) -> None:
        info = method_info("配方法")
        assert info.category is MethodCategory.ALGEBRA
        assert info.scenario

    def test_method_info_unknown_raises(self) -> None:
        with pytest.raises(UnknownMethodError):
            method_info("外星方法")

    def test_catalog_complete(self) -> None:
        # 三大类都有方法。
        cats = {info.category for info in METHOD_CATALOG.values()}
        assert cats == {MethodCategory.ALGEBRA, MethodCategory.GEOMETRY, MethodCategory.GENERAL}


class TestMethodFrequency:
    def test_for_question(self, seeded_db: Database) -> None:
        methods = methods_for_question(seeded_db, seeded_db._ids["q1"])
        assert "换元法" in methods and "数形结合" in methods

    def test_for_missing_question(self, seeded_db: Database) -> None:
        assert methods_for_question(seeded_db, 9999) == []

    def test_frequency_category(self, seeded_db: Database) -> None:
        usages = method_frequency(seeded_db, category="函数")
        names = {u.name for u in usages}
        assert "换元法" in names and "分离参数" in names
        # 频率求和 ≈ 1。
        assert abs(sum(u.frequency for u in usages) - 1.0) < 0.05

    def test_frequency_all(self, seeded_db: Database) -> None:
        usages = method_frequency(seeded_db)
        assert any(u.name == "数学归纳法" for u in usages)  # 数列题里的方法

    def test_frequency_empty_db(self, db: Database) -> None:
        assert method_frequency(db) == []


class TestThinkingModels:
    def test_six_models(self) -> None:
        models = get_thinking_models()
        assert len(models) == 6
        assert {m.name for m in models} >= {"正向推导", "转化与化归", "分类与整合"}

    def test_get_by_name(self) -> None:
        assert get_thinking_model("逆向思考") is not None
        assert get_thinking_model("不存在") is None

    def test_recommend_by_feature(self) -> None:
        names = [m.name for m in recommend_thinking_models("含参数 a 的恒成立问题")]
        assert "转化与化归" in names and "分类与整合" in names

    def test_recommend_default(self) -> None:
        names = [m.name for m in recommend_thinking_models("普通计算题")]
        assert names == ["正向推导"]

    def test_recommend_limit(self) -> None:
        assert len(recommend_thinking_models("含参恒成立猜想规律", limit=1)) == 1
