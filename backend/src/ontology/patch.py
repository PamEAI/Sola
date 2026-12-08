"""本体补丁应用与 diff 生成。

使用 rdflib 直接操作 Turtle 文件，支持增删改类、属性、步骤等。
"""

import json
import logging
import os
import shutil
from typing import Any

import rdflib
from rdflib import Namespace, URIRef, Literal, RDF, RDFS, OWL, XSD

logger = logging.getLogger(__name__)


def load_graph(file_path: str) -> rdflib.Graph:
    g = rdflib.Graph()
    g.parse(file_path, format="turtle")
    return g


def save_graph(g: rdflib.Graph, file_path: str) -> None:
    os.makedirs(os.path.dirname(file_path), exist_ok=True)
    g.serialize(file_path, format="turtle")


def _ns(iri: str) -> Namespace:
    return Namespace(iri if iri.endswith(("#", "/")) else iri + "#")


def _ref(g: rdflib.Graph, ns: Namespace, name: str) -> URIRef:
    return ns[name]


def apply_patch(
    source_path: str,
    target_path: str,
    operations: list[dict],
    namespace: str,
) -> dict[str, Any]:
    """将补丁操作应用到本体副本，并返回影响摘要。

    Args:
        source_path: 原始本体文件路径
        target_path: 输出副本路径
        operations: 操作列表
        namespace: 本体命名空间 IRI

    Returns:
        {"success": bool, "affected": list, "error": str|None}
    """
    shutil.copy2(source_path, target_path)
    g = load_graph(target_path)
    ns = _ns(namespace)

    affected = []

    for op in operations:
        op_type = op.get("op")
        if op_type == "add_class":
            name = op["name"]
            parent = op.get("parent", "Thing")
            label = op.get("label", name)
            cls = _ref(g, ns, name)
            g.add((cls, RDF.type, OWL.Class))
            g.add((cls, RDFS.label, Literal(label, lang="zh")))
            parent_ref = _ref(g, ns, parent) if ":" not in parent and "/" not in parent else URIRef(parent)
            g.add((cls, RDFS.subClassOf, parent_ref))
            affected.append(f"添加类 {name}，继承自 {parent}")

        elif op_type == "add_data_property":
            name = op["name"]
            domain = op.get("domain", "ReviewStep")
            range_ = op.get("range", "string")
            label = op.get("label", name)
            prop = _ref(g, ns, name)
            g.add((prop, RDF.type, OWL.DatatypeProperty))
            g.add((prop, RDFS.label, Literal(label, lang="zh")))
            g.add((prop, RDFS.domain, _ref(g, ns, domain)))
            xsd_type = XSD.string
            if range_ == "integer":
                xsd_type = XSD.integer
            elif range_ == "boolean":
                xsd_type = XSD.boolean
            g.add((prop, RDFS.range, xsd_type))
            affected.append(f"添加数据属性 {name}，域 {domain}，值域 {range_}")

        elif op_type == "add_object_property":
            name = op["name"]
            domain = op.get("domain", "ReviewProcess")
            range_ = op.get("range", "ReviewStep")
            prop = _ref(g, ns, name)
            g.add((prop, RDF.type, OWL.ObjectProperty))
            g.add((prop, RDFS.domain, _ref(g, ns, domain)))
            g.add((prop, RDFS.range, _ref(g, ns, range_)))
            affected.append(f"添加对象属性 {name}")

        elif op_type == "add_step":
            process_name = op.get("process", "ContractReviewFlow")
            step_name = op["name"]
            order = op.get("order", 1)
            action = op.get("action", "tool")
            tool = op.get("tool", "")
            params = op.get("parameters", {})
            output_var = op.get("output_var", "")
            description = op.get("description", "")
            form_type = op.get("form_type", "")
            options = op.get("options", [])

            step_ref = _ref(g, ns, step_name)
            g.add((step_ref, RDF.type, OWL.NamedIndividual))
            g.add((step_ref, RDF.type, _ref(g, ns, "ReviewStep")))
            g.add((step_ref, RDFS.label, Literal(step_name, lang="zh")))
            g.add((step_ref, _ref(g, ns, "stepOrder"), Literal(int(order), datatype=XSD.integer)))
            g.add((step_ref, _ref(g, ns, "action"), Literal(action)))
            if tool:
                g.add((step_ref, _ref(g, ns, "usesTool"), Literal(tool)))
            if params:
                g.add((step_ref, _ref(g, ns, "hasParameter"), Literal(json.dumps(params, ensure_ascii=False))))
            if output_var:
                g.add((step_ref, _ref(g, ns, "outputVar"), Literal(output_var)))
            if description:
                g.add((step_ref, _ref(g, ns, "stepDescription"), Literal(description)))
            if form_type:
                g.add((step_ref, _ref(g, ns, "formType"), Literal(form_type)))
            if options:
                g.add((step_ref, _ref(g, ns, "options"), Literal(json.dumps(options, ensure_ascii=False))))

            process_ref = _ref(g, ns, process_name)
            g.add((process_ref, _ref(g, ns, "hasStep"), step_ref))
            affected.append(f"向流程 {process_name} 添加步骤 {step_name}")

        elif op_type == "update_individual_data":
            individual = op["individual"]
            prop_name = op["property"]
            value = op["value"]
            ind_ref = _ref(g, ns, individual)
            prop_ref = _ref(g, ns, prop_name)
            g.remove((ind_ref, prop_ref, None))
            if isinstance(value, (dict, list)):
                value = json.dumps(value, ensure_ascii=False)
            g.add((ind_ref, prop_ref, Literal(value)))
            affected.append(f"更新 {individual}.{prop_name}")

        else:
            return {"success": False, "affected": affected, "error": f"未知操作: {op_type}"}

    save_graph(g, target_path)
    return {"success": True, "affected": affected, "error": None}


def compute_diff(original_path: str, modified_path: str) -> dict[str, Any]:
    """计算两个本体文件之间的三元组差异。"""
    g1 = load_graph(original_path)
    g2 = load_graph(modified_path)

    added = []
    removed = []

    for s, p, o in g2:
        if (s, p, o) not in g1:
            added.append(_triple_str(s, p, o))
    for s, p, o in g1:
        if (s, p, o) not in g2:
            removed.append(_triple_str(s, p, o))

    return {"added_count": len(added), "removed_count": len(removed), "added": added[:50], "removed": removed[:50]}


def _triple_str(s, p, o) -> str:
    def _n(x):
        if isinstance(x, URIRef):
            return x.n3()
        return str(x)
    return f"{_n(s)} {_n(p)} {_n(o)} ."
