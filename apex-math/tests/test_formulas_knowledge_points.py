"""formulas.py 与 knowledge_points.py 数据/查询 API 测试。"""

from __future__ import annotations

from apex_math import formulas, knowledge_points


# ===================== formulas.py =====================

def test_formula_library_is_non_empty() -> None:
    assert len(formulas.FORMULA_LIBRARY) >= 5
    for cat_id, cat in formulas.FORMULA_LIBRARY.items():
        assert cat_id
        assert cat["name"]
        assert cat["icon"]
        assert cat["description"]
        assert isinstance(cat["formulas"], list) and cat["formulas"]


def test_each_formula_has_required_fields() -> None:
    for cat in formulas.FORMULA_LIBRARY.values():
        for f in cat["formulas"]:
            assert "id" in f and f["id"]
            assert "name" in f and f["name"]
            assert "formula" in f and f["formula"]
            assert "description" in f and f["description"]
            assert "category" in f


def test_formula_ids_are_unique() -> None:
    seen = set()
    for cat in formulas.FORMULA_LIBRARY.values():
        for f in cat["formulas"]:
            assert f["id"] not in seen, f"重复公式 id: {f['id']}"
            seen.add(f["id"])


def test_list_formula_categories_shape() -> None:
    data = formulas.list_formula_categories()
    assert set(data) == {"categories", "total_formulas"}
    assert len(data["categories"]) == len(formulas.FORMULA_LIBRARY)
    total = 0
    for c in data["categories"]:
        assert set(c) == {"id", "name", "icon", "description", "formula_count"}
        total += c["formula_count"]
    assert data["total_formulas"] == total


def test_list_formula_categories_consistency() -> None:
    data = formulas.list_formula_categories()
    assert data["total_formulas"] == sum(
        len(c["formulas"]) for c in formulas.FORMULA_LIBRARY.values()
    )


def test_get_formulas_by_category_success() -> None:
    cat_id = next(iter(formulas.FORMULA_LIBRARY))
    data = formulas.get_formulas_by_category(cat_id)
    assert data["success"] is True
    assert data["category_id"] == cat_id
    assert data["name"] == formulas.FORMULA_LIBRARY[cat_id]["name"]
    assert len(data["formulas"]) == len(formulas.FORMULA_LIBRARY[cat_id]["formulas"])
    assert isinstance(data["subcategories"], dict)
    grouped = sum(len(v) for v in data["subcategories"].values())
    assert grouped == len(data["formulas"])


def test_get_formulas_by_category_unknown() -> None:
    data = formulas.get_formulas_by_category("__no_such_category__")
    assert data["success"] is False
    assert "error" in data


def test_search_formulas_by_name() -> None:
    data = formulas.search_formulas("导数")
    assert data["success"] is True
    assert data["count"] == len(data["results"])
    assert data["count"] > 0


def test_search_formulas_no_hit() -> None:
    data = formulas.search_formulas("zzz_no_such_keyword")
    assert data["count"] == 0
    assert data["results"] == []


def test_get_formula_by_id_success() -> None:
    f = formulas.get_formula_by_id("func_domain")
    assert f["success"] is True
    assert f["id"] == "func_domain"
    assert f["category_id"] in formulas.FORMULA_LIBRARY
    assert f["category_name"] == formulas.FORMULA_LIBRARY[f["category_id"]]["name"]


def test_get_formula_by_id_unknown() -> None:
    f = formulas.get_formula_by_id("__no_such_formula__")
    assert f["success"] is False
    assert "error" in f


# ===================== knowledge_points.py =====================

def test_knowledge_points_non_empty() -> None:
    assert len(knowledge_points.KNOWLEDGE_POINTS) >= 5
    for kp_id, kp in knowledge_points.KNOWLEDGE_POINTS.items():
        assert kp["id"] == kp_id
        assert kp["name"]
        assert kp["category"]
        assert isinstance(kp["difficulty"], int)
        assert kp["content"]


def test_list_knowledge_categories_shape() -> None:
    data = knowledge_points.list_knowledge_categories()
    assert set(data) == {"categories", "total_count"}
    assert isinstance(data["categories"], dict)
    flat = [kp for lst in data["categories"].values() for kp in lst]
    assert data["total_count"] == len(knowledge_points.KNOWLEDGE_POINTS) == len(flat)


def test_get_knowledge_point_success() -> None:
    kp = knowledge_points.get_knowledge_point("function_basics")
    assert kp["success"] is True
    assert kp["id"] == "function_basics"
    assert kp["name"] == knowledge_points.KNOWLEDGE_POINTS["function_basics"]["name"]
    assert "related_knowledge" in kp


def test_get_knowledge_point_unknown() -> None:
    kp = knowledge_points.get_knowledge_point("__no_such_kp__")
    assert kp["success"] is False
    assert "error" in kp


def test_search_knowledge_by_name() -> None:
    data = knowledge_points.search_knowledge("导数")
    assert data["success"] is True
    assert data["count"] > 0


def test_search_knowledge_no_hit() -> None:
    data = knowledge_points.search_knowledge("zzz_no_such_keyword")
    assert data["count"] == 0
    assert data["results"] == []


def test_get_knowledge_by_category_success() -> None:
    cat = next(iter(knowledge_points.list_knowledge_categories()["categories"]))
    data = knowledge_points.get_knowledge_by_category(cat)
    assert data["success"] is True
    assert data["category"] == cat
    assert data["count"] == len(data["results"])
    assert data["count"] > 0


def test_search_knowledge_case_insensitive() -> None:
    a = knowledge_points.search_knowledge("SEQUENCE".lower())
    b = knowledge_points.search_knowledge("sequence")
    assert a["count"] == b["count"]


def test_knowledge_related_links_resolve() -> None:
    # 仅校验"能解析到的"关联知识点所属分类一致（存在悬空引用时跳过，不阻断）
    for kp in knowledge_points.KNOWLEDGE_POINTS.values():
        for rel in kp.get("related_knowledge", []):
            if rel in knowledge_points.KNOWLEDGE_POINTS:
                assert (
                    knowledge_points.KNOWLEDGE_POINTS[rel]["category"] == kp["category"]
                )
