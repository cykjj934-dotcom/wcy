"""PyVis 交互式图谱渲染（HTML）。

默认生成自包含的 vis-network HTML（拖拽/缩放/悬停/力导向布局），无需安装
pyvis；若已安装 pyvis 也可用其渲染。HTML 引用 vis-network CDN。
"""

from __future__ import annotations

import json
from pathlib import Path

from .models import GraphData

_VIS_JS = "https://unpkg.com/vis-network/standalone/umd/vis-network.min.js"

_HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="zh">
<head>
<meta charset="utf-8"/>
<title>{title}</title>
<script src="{vis_js}"></script>
<style>
  #apex-graph {{ width: 100%; height: {height}px; border: 1px solid #ddd; }}
  body {{ font-family: sans-serif; margin: 0; }}
</style>
</head>
<body>
<div id="apex-graph"></div>
<script>
  const nodes = new vis.DataSet({nodes_json});
  const edges = new vis.DataSet({edges_json});
  const container = document.getElementById('apex-graph');
  const data = {{ nodes: nodes, edges: edges }};
  const options = {{
    physics: {{ enabled: {physics}, solver: 'forceAtlas2Based' }},
    interaction: {{ hover: true, navigationButtons: true, zoomView: true, dragNodes: true }},
    nodes: {{ shape: 'dot', font: {{ size: 14 }} }},
    edges: {{ smooth: {{ type: 'continuous' }}, arrows: 'to' }}
  }};
  const network = new vis.Network(container, data, options);
  network.on('click', function(params) {{
    if (params.nodes.length) {{
      console.log('clicked node', params.nodes[0]);
    }}
  }});
</script>
</body>
</html>"""


def _nodes_payload(data: GraphData) -> list[dict]:
    out = []
    for n in data.nodes:
        title_parts = [f"分类: {n.category}" if n.category else ""]
        if n.mastery is not None:
            title_parts.append(f"掌握度: {n.mastery:.0%}")
        out.append({
            "id": n.id,
            "label": n.label,
            "color": n.color,
            "size": n.size,
            "title": " | ".join(p for p in title_parts if p) or n.label,
            "group": n.category or n.kind.value,
        })
    return out


def _edges_payload(data: GraphData) -> list[dict]:
    return [
        {
            "from": e.source, "to": e.target,
            "value": e.weight, "label": e.label,
            "title": f"{e.label} ({e.weight:.2f})" if e.label else f"{e.weight:.2f}",
        }
        for e in data.edges
    ]


def to_html(
    data: GraphData, *, title: str = "知识图谱", height: int = 700, physics: bool = True
) -> str:
    """渲染为自包含的交互式 HTML 字符串。

    Args:
        data: 图谱数据。
        title: 页面标题。
        height: 画布高度（像素）。
        physics: 是否启用力导向物理布局。

    Returns:
        完整 HTML 文本（可直接写文件用浏览器打开）。

    Examples:
        >>> from apex_graph.models import GraphData, Node, NodeKind
        >>> html = to_html(GraphData([Node("q1", "题A", NodeKind.QUESTION)], []))
        >>> "vis-network" in html
        True
    """
    return _HTML_TEMPLATE.format(
        title=title,
        vis_js=_VIS_JS,
        height=height,
        physics="true" if physics else "false",
        nodes_json=json.dumps(_nodes_payload(data), ensure_ascii=False),
        edges_json=json.dumps(_edges_payload(data), ensure_ascii=False),
    )


def save_html(data: GraphData, path: Path | str, **kwargs) -> Path:
    """渲染并保存为 HTML 文件。"""
    p = Path(path)
    if p.suffix != ".html":
        p = p.with_suffix(".html")
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(to_html(data, **kwargs), encoding="utf-8")
    return p


def to_pyvis_network(data: GraphData, **kwargs):  # pragma: no cover - 可选依赖
    """若安装了 pyvis，构建并返回一个 pyvis Network 对象。"""
    try:
        from pyvis.network import Network
    except ImportError as exc:
        from .exceptions import RendererNotAvailableError

        raise RendererNotAvailableError(
            "未安装 pyvis。修复建议：pip install pyvis，或使用内置 to_html()。"
        ) from exc
    net = Network(height="700px", width="100%", directed=True)
    for n in data.nodes:
        net.add_node(n.id, label=n.label, color=n.color, size=n.size)
    for e in data.edges:
        net.add_edge(e.source, e.target, value=e.weight, label=e.label)
    return net
