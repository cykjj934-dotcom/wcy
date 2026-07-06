"""apex-mindmap OPML 格式 + 数据模型测试。"""

from __future__ import annotations

from xml.etree import ElementTree

from apex_db import Database

from apex_mindmap import generate_full_mindmap, to_opml
from apex_mindmap.models import Mindmap, MindmapKind, MindNode


def _sample() -> Mindmap:
    root = MindNode("知识体系")
    cat = root.add_child(MindNode("函数 & 导数", mastery=0.9, question_count=2))
    cat.add_child(MindNode("子题 <x>", mastery=0.3, question_id=7))
    return Mindmap(root, "测试 & 导图", MindmapKind.FULL)


class TestOPML:
    def test_valid_xml(self) -> None:
        # 含 & 和 < 的内容必须被正确转义，能被 XML 解析器解析。
        tree = ElementTree.fromstring(to_opml(_sample()))
        assert tree.tag == "opml"
        assert tree.attrib["version"] == "2.0"

    def test_head_title_escaped(self) -> None:
        tree = ElementTree.fromstring(to_opml(_sample()))
        title = tree.find("./head/title")
        assert title is not None and title.text == "测试 & 导图"

    def test_outline_nesting(self) -> None:
        tree = ElementTree.fromstring(to_opml(_sample()))
        body = tree.find("body")
        root_outline = body.find("outline")
        assert root_outline is not None
        # 根 → 分类 → 子题。
        cat = root_outline.find("outline")
        assert cat is not None and cat.find("outline") is not None

    def test_qid_attribute(self) -> None:
        tree = ElementTree.fromstring(to_opml(_sample()))
        # 叶子带 _qid。
        leaves = [o for o in tree.iter("outline") if o.get("_qid")]
        assert leaves and leaves[0].get("_qid") == "7"

    def test_real_db(self, map_db: Database) -> None:
        opml = to_opml(generate_full_mindmap(map_db))
        tree = ElementTree.fromstring(opml)
        assert tree.tag == "opml"


class TestModels:
    def test_walk_order(self) -> None:
        root = MindNode("a", [MindNode("b"), MindNode("c", [MindNode("d")])])
        assert [n.label for n in root.walk()] == ["a", "b", "c", "d"]

    def test_add_child_returns_child(self) -> None:
        root = MindNode("root")
        child = root.add_child(MindNode("child"))
        assert child.label == "child" and root.children == [child]

    def test_display_label(self) -> None:
        node = MindNode("函数", mastery=0.9, question_count=3, accuracy=0.8)
        label = node.display_label
        assert "🟢" in label and "3题" in label and "80%" in label

    def test_display_label_no_stats(self) -> None:
        assert MindNode("纯标签").display_label == "纯标签"

    def test_is_leaf(self) -> None:
        assert MindNode("leaf").is_leaf
        assert not MindNode("parent", [MindNode("c")]).is_leaf

    def test_to_dict(self) -> None:
        node = MindNode("a", [MindNode("b")], mastery=0.5, question_id=1)
        d = node.to_dict()
        assert d["label"] == "a" and d["children"][0]["label"] == "b"

    def test_mindmap_helpers(self) -> None:
        mm = Mindmap(MindNode("r", [MindNode("c")]), "t", MindmapKind.FULL)
        assert mm.node_count() == 2
        assert not mm.is_empty
        assert Mindmap(MindNode("r"), "t", MindmapKind.FULL).is_empty
