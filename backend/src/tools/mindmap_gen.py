"""
mindmap_gen.py — 思维导图/流程图生成工具
大纲文本 → 思维导图；节点/连线数据 → 流程图/组织架构图。
底层使用 graphviz 渲染 PNG/SVG。
依赖：graphviz（Python 绑定 + 系统 graphviz）
"""

import json
import os
import re
import uuid
from typing import Dict, List, Optional

from src.config import settings


# ── 样式配置 ──────────────────────────────────────────────

STYLES = {
    "default": {
        "fontname": "PingFang SC,Microsoft YaHei,Noto Sans SC,sans-serif",
        "root_color": "#00B6A1",
        "root_fontcolor": "white",
        "branch_colors": [
            "#3b82f6", "#8b5cf6", "#ef4444",
            "#f59e0b", "#10b981", "#ec4899",
        ],
        "leaf_color": "#f1f5f9",
        "leaf_fontcolor": "#111827",
        "edge_color": "#94a3b8",
        "bg_color": "white",
    },
    "modern": {
        "fontname": "PingFang SC,Microsoft YaHei,Noto Sans SC,sans-serif",
        "root_color": "#111827",
        "root_fontcolor": "white",
        "branch_colors": ["#6366f1", "#06b6d4", "#84cc16", "#f97316"],
        "leaf_color": "#f8fafc",
        "leaf_fontcolor": "#374151",
        "edge_color": "#cbd5e1",
        "bg_color": "#f8fafc",
    },
    "colorful": {
        "fontname": "PingFang SC,Microsoft YaHei,Noto Sans SC,sans-serif",
        "root_color": "#7c3aed",
        "root_fontcolor": "white",
        "branch_colors": [
            "#f43f5e", "#0ea5e9", "#22c55e",
            "#eab308", "#f97316", "#a855f7",
        ],
        "leaf_color": "#faf5ff",
        "leaf_fontcolor": "#1e1b4b",
        "edge_color": "#a78bfa",
        "bg_color": "white",
    },
}


def mindmap_gen(
    content: str = "",
    layout: str = "mindmap",
    title: str = "",
    direction: str = "LR",
    style: str = "default",
    output_format: str = "png",
    nodes: Optional[List[Dict]] = None,
    edges: Optional[List[Dict]] = None,
    **kwargs,
) -> str:
    """
    思维导图 / 流程图生成工具。

    Args:
        content: 大纲文本（Markdown 缩进列表），layout=mindmap 时使用
            示例:
                - 合同审查要点
                  - 主体资格
                    - 营业执照
                    - 资质证书
                  - 条款审查
                    - 违约责任
                    - 争议解决
        layout: 图表类型 —
            "mindmap": 思维导图（从大纲生成）
            "flowchart": 流程图（从 nodes/edges 生成）
            "orgchart": 组织架构图（层级布局）
        title: 图表标题
        direction: 方向 — "LR"（左到右）/ "TB"（上到下）
        style: 样式 — "default" / "modern" / "colorful"
        output_format: 输出格式 — "png" / "svg"
        nodes: 流程图节点列表
            每项 {"id": str, "label": str, "shape": str?, "color": str?}
            shape: "rect"(矩形) / "diamond"(菱形) / "oval"(椭圆) / "parallelogram"
        edges: 流程图连线列表
            每项 {"from": str, "to": str, "label": str?}

    Returns:
        生成的图片文件路径与元数据
    """
    exports_dir = settings.exports_dir
    os.makedirs(exports_dir, exist_ok=True)

    try:
        import graphviz  # noqa: F401
    except ImportError:
        return json.dumps(
            {
                "error": "graphviz 库未安装",
                "install": "pip install graphviz && apt install graphviz",
            },
            ensure_ascii=False,
        )

    if layout == "mindmap":
        return _gen_mindmap(content, title, direction, style, output_format, exports_dir)
    elif layout in ("flowchart", "orgchart"):
        return _gen_flowchart(
            nodes or [], edges or [], title, direction, style, layout,
            output_format, exports_dir,
        )
    else:
        return json.dumps(
            {"error": f"未知布局: {layout}，支持: mindmap / flowchart / orgchart"},
            ensure_ascii=False,
        )


# ── 大纲解析 ──────────────────────────────────────────────

def _parse_outline(text: str) -> list:
    """解析 Markdown 缩进列表为树结构。"""
    lines = [l for l in text.strip().splitlines() if l.strip()]
    if not lines:
        return []

    root_nodes = []
    stack = []  # (indent_level, node_ref)

    for line in lines:
        stripped = line.lstrip()
        indent = len(line) - len(stripped)
        label = re.sub(r"^[-*+]\s*", "", stripped).strip()
        if not label:
            continue

        node = {"label": label, "children": []}

        while stack and stack[-1][0] >= indent:
            stack.pop()

        if stack:
            stack[-1][1]["children"].append(node)
        else:
            root_nodes.append(node)

        stack.append((indent, node))

    return root_nodes


# ── 思维导图渲染 ──────────────────────────────────────────

def _gen_mindmap(content, title, direction, style, output_format, exports_dir):
    import graphviz

    if not content.strip():
        return json.dumps({"error": "大纲内容不能为空"}, ensure_ascii=False)

    tree = _parse_outline(content)
    if not tree:
        return json.dumps(
            {"error": "未能解析大纲，请使用 Markdown 缩进列表格式（如 '- 主题\\n  - 子项'）"},
            ensure_ascii=False,
        )

    s = STYLES.get(style, STYLES["default"])
    g = graphviz.Digraph(
        format="svg" if output_format == "svg" else "png",
        engine="dot",
        graph_attr={
            "rankdir": direction, "bgcolor": s["bg_color"],
            "pad": "0.5", "nodesep": "0.4", "ranksep": "0.6",
            "fontname": s["fontname"],
        },
        node_attr={
            "fontname": s["fontname"], "fontsize": "13",
            "style": "filled", "penwidth": "0",
        },
        edge_attr={
            "color": s["edge_color"], "penwidth": "1.5", "arrowhead": "none",
        },
    )

    if title:
        g.attr(label=title, labelloc="t", fontsize="20", fontcolor=s["root_color"])

    counter = [0]

    def _add_nodes(nodes, parent_id=None, depth=0, branch_idx=0):
        for i, node in enumerate(nodes):
            nid = f"n{counter[0]}"
            counter[0] += 1

            is_root = depth == 0
            has_children = bool(node.get("children"))

            if is_root:
                attrs = {
                    "shape": "box",
                    "fillcolor": s["root_color"],
                    "fontcolor": s["root_fontcolor"],
                    "fontsize": "16",
                    "style": "filled,rounded",
                    "penwidth": "0",
                    "margin": "0.2,0.1",
                }
            elif has_children:
                color = s["branch_colors"][branch_idx % len(s["branch_colors"])]
                attrs = {
                    "shape": "box",
                    "fillcolor": color,
                    "fontcolor": "white",
                    "fontsize": "13",
                    "style": "filled,rounded",
                    "penwidth": "0",
                    "margin": "0.15,0.08",
                }
            else:
                attrs = {
                    "shape": "box",
                    "fillcolor": s["leaf_color"],
                    "fontcolor": s["leaf_fontcolor"],
                    "fontsize": "12",
                    "style": "filled,rounded",
                    "penwidth": "1",
                    "color": "#d1d5db",
                    "margin": "0.12,0.06",
                }

            g.node(nid, label=node["label"], **attrs)

            if parent_id is not None:
                g.edge(parent_id, nid)

            if node.get("children"):
                next_bi = branch_idx if is_root else branch_idx + (i if depth == 0 else 0)
                _add_nodes(node["children"], nid, depth + 1, next_bi)

    _add_nodes(tree)

    uid = uuid.uuid4().hex[:8]
    output_path = os.path.join(exports_dir, f"mindmap_{uid}")
    rendered = g.render(output_path, cleanup=True)

    return json.dumps(
        {
            "action": "mindmap_gen",
            "layout": "mindmap",
            "file_path": rendered,
            "title": title,
            "node_count": counter[0],
            "message": f"思维导图已生成，共 {counter[0]} 个节点",
        },
        ensure_ascii=False,
    )


# ── 流程图/架构图渲染 ──────────────────────────────────────

def _gen_flowchart(nodes, edges, title, direction, style, layout, output_format, exports_dir):
    import graphviz

    if not nodes:
        return json.dumps({"error": "节点列表不能为空"}, ensure_ascii=False)

    s = STYLES.get(style, STYLES["default"])

    shape_map = {
        "rect": "box", "box": "box",
        "diamond": "diamond", "oval": "oval", "circle": "circle",
        "parallelogram": "parallelogram", "hexagon": "hexagon",
    }

    g = graphviz.Digraph(
        format="svg" if output_format == "svg" else "png",
        engine="dot",
        graph_attr={
            "rankdir": direction, "bgcolor": s["bg_color"],
            "pad": "0.5", "nodesep": "0.5", "ranksep": "0.7",
            "fontname": s["fontname"],
        },
        node_attr={
            "fontname": s["fontname"], "fontsize": "13",
            "style": "filled,rounded", "margin": "0.15,0.08",
        },
        edge_attr={
            "fontname": s["fontname"], "fontsize": "11",
            "color": s["edge_color"], "penwidth": "1.5",
        },
    )

    if title:
        g.attr(label=title, labelloc="t", fontsize="20", fontcolor=s["root_color"])

    for i, node in enumerate(nodes):
        nid = node["id"]
        label = node.get("label", nid)
        shape = shape_map.get(node.get("shape", "rect"), "box")
        color = node.get("color", s["branch_colors"][i % len(s["branch_colors"])])

        attrs = {"shape": shape, "fillcolor": color, "fontcolor": "white"}
        if shape == "diamond":
            attrs["fillcolor"] = "#fbbf24"
            attrs["fontcolor"] = "#111827"

        g.node(nid, label=label, **attrs)

    for edge in edges:
        attrs = {}
        if edge.get("label"):
            attrs["label"] = f" {edge['label']} "
            attrs["fontcolor"] = "#6b7280"
        g.edge(edge["from"], edge["to"], **attrs)

    uid = uuid.uuid4().hex[:8]
    output_path = os.path.join(exports_dir, f"flowchart_{uid}")
    rendered = g.render(output_path, cleanup=True)

    label = "流程图" if layout == "flowchart" else "组织架构图"
    return json.dumps(
        {
            "action": "mindmap_gen",
            "layout": layout,
            "file_path": rendered,
            "title": title,
            "node_count": len(nodes),
            "edge_count": len(edges),
            "message": f"{label}已生成，{len(nodes)} 个节点，{len(edges)} 条连线",
        },
        ensure_ascii=False,
    )
