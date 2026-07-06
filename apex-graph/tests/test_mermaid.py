"""Mermaid 与 HTML 渲染测试。"""

from __future__ import annotations

from pathlib import Path

from apex_db import Database
from apex_graph import (
    build_combined_graph,
    build_question_graph,
    save_html,
    to_html,
    to_mermaid,
    to_mindmap,
)
from apex_graph.models import GraphData, Node, NodeKind


def test_mermaid_flowchart(graph_db: Database) -> None:
    g = build_question_graph(graph_db)
    src = to_mermaid(g)
    assert src.startswith("graph TD")
    # 含节点与边
    assert "-->" in src
    assert "classDef" in src  # 着色


def test_mermaid_direction() -> None:
    g = GraphData([Node("q1", "题A", NodeKind.QUESTION, category="导数")], [])
    assert to_mermaid(g, direction="LR").startswith("graph LR")
    # 非法方向回退 TD
    assert to_mermaid(g, direction="XX").startswith("graph TD")


def test_mermaid_escapes_special_chars() -> None:
    g = GraphData([Node("q1", '含[括号]和"引号"|竖线', NodeKind.QUESTION)], [])
    src = to_mermaid(g)
    assert "[括号]" not in src  # 方括号被替换
    assert '"引号"' not in src or "'引号'" in src


def test_mermaid_knowledge_node_shape() -> None:
    g = GraphData([Node("k1", "导数", NodeKind.KNOWLEDGE, category="导数")], [])
    src = to_mermaid(g)
    assert "k1([" in src  # 知识点用圆角形状


def test_mindmap(graph_db: Database) -> None:
    g = build_question_graph(graph_db)
    mm = to_mindmap(g, root_label="导数网络")
    assert mm.startswith("mindmap")
    assert "导数网络" in mm


def test_mindmap_empty() -> None:
    mm = to_mindmap(GraphData([], []))
    assert mm.startswith("mindmap")


def test_to_html(graph_db: Database) -> None:
    g = build_combined_graph(graph_db)
    html = to_html(g, title="测试图谱")
    assert "<!DOCTYPE html>" in html
    assert "vis-network" in html
    assert "测试图谱" in html
    # 节点数据嵌入
    assert "new vis.DataSet" in html


def test_to_html_physics_toggle() -> None:
    g = GraphData([Node("q1", "A", NodeKind.QUESTION)], [])
    assert "enabled: true" in to_html(g, physics=True)
    assert "enabled: false" in to_html(g, physics=False)


def test_save_html(graph_db: Database, tmp_path: Path) -> None:
    g = build_question_graph(graph_db)
    out = save_html(g, tmp_path / "graph")
    assert out.exists()
    assert out.suffix == ".html"
    assert "vis-network" in out.read_text(encoding="utf-8")
