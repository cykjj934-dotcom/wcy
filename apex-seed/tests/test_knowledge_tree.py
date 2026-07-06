"""知识点体系测试。"""

from __future__ import annotations

from apex_db import Database
from apex_db.crud import knowledge as knowledge_crud
from apex_seed import count_nodes, get_knowledge_tree, iter_flat, seed_knowledge

# 新高考 7 大核心知识模块。
TOP_CATEGORIES = {
    "基础工具", "函数与导数", "数列与不等式", "立体几何",
    "平面解析几何", "概率统计", "推理与证明",
}


def test_tree_covers_all_top_categories() -> None:
    tree = get_knowledge_tree()
    names = {node["name"] for node in tree}
    assert TOP_CATEGORIES.issubset(names)


def test_node_names_globally_unique() -> None:
    # _top_category 以 name 回溯父链，名称必须全局唯一
    names = [node["name"] for node, _p, _l in iter_flat()]
    assert len(names) == len(set(names))


def test_count_and_flat_consistent() -> None:
    flat = iter_flat()
    assert count_nodes() == len(flat)
    assert count_nodes() >= 70  # 7 模块共 70 个三级知识点 + 各级节点
    # 顶层节点 level 为 1，对齐 7 大核心模块
    top = [n for n, parent, level in flat if level == 1]
    assert len(top) == 7


def test_leaf_knowledge_point_count() -> None:
    # 三级知识点（叶子，无 children）：7 模块 70 个 + 三角函数 4 个 = 74
    leaves = [n for n, _p, _l in iter_flat() if not n.get("children")]
    assert len(leaves) == 74


def test_seed_builds_hierarchy(db: Database) -> None:
    name_to_id = seed_knowledge(db)
    assert len(name_to_id) == count_nodes()
    # 「函数的单调性」的父节点应是「函数概念与性质」
    mono = knowledge_crud.find_by_name(db, "函数的单调性")
    parent = knowledge_crud.get(db, mono.parent_id)
    assert parent.name == "函数概念与性质"
    # 顶层「函数与导数」无父节点
    func = knowledge_crud.find_by_name(db, "函数与导数")
    assert func.parent_id is None


def test_seed_is_idempotent(db: Database) -> None:
    seed_knowledge(db)
    first = len(knowledge_crud.list_children(db, None))
    seed_knowledge(db)  # 再次导入
    second = len(knowledge_crud.list_children(db, None))
    assert first == second == 7  # 顶层仍是 7 个，无重复


def test_seed_progress_callback(db: Database) -> None:
    seen: list[int] = []
    seed_knowledge(db, progress_callback=lambda p, _t: seen.append(p))
    assert seen and seen[-1] == 100
