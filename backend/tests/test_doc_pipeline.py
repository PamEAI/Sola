"""doc-pipeline 可选剧本回归测试。

覆盖：classifier 路由（压缩包/批量关键词、PPT 不误入）、planner JSON 路径
提取（{{var.key}}）、doc_pipeline.ttl 本体加载与 12 步顺序。
"""

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest

from src.ontology.classifier import QueryClass, classify_query, resolve_ontology_process
from src.ontology.engine import OntologyEngine
from src.ontology.planner import render_step_parameters

DOC_PIPELINE_IRI = "http://sola.local/ontology/doc-pipeline#DocPipelineFlow"
TTL = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src", "ontology", "data", "doc_pipeline.ttl")


# ---------- classifier 路由 ----------

def test_classify_complex_for_archive():
    assert classify_query("帮我解开这个压缩包并处理里面的文件") == QueryClass.COMPLEX
    assert classify_query("批量解析这些 PDF 文件") == QueryClass.COMPLEX


def test_resolve_doc_pipeline_iri():
    assert resolve_ontology_process("解开这个压缩包然后解析所有 PDF") == DOC_PIPELINE_IRI
    assert resolve_ontology_process("帮我批量提取这些文件的字段") == DOC_PIPELINE_IRI
    assert resolve_ontology_process("整理文件并重命名") == DOC_PIPELINE_IRI


def test_ppt_query_not_misrouted_to_doc_pipeline():
    # "看看这个ppt" 无创建动词 → 不判 complex（保持 PPT 组合判定不回归）
    assert classify_query("看看这个ppt文件") != QueryClass.COMPLEX
    assert resolve_ontology_process("看看这个ppt") is None


# ---------- planner JSON 路径提取 ----------

def test_render_plain_var():
    params, unresolved = render_step_parameters({"a": "{{x}}"}, {"x": "hello"})
    assert params == {"a": "hello"} and unresolved == []


def test_render_json_path_from_string():
    # 工具输出为 JSON 字符串存 context，{{var.job_id}} 应提取嵌套字段
    out = json.dumps({"job_id": "abc-123", "total_files": 5}, ensure_ascii=False)
    params, unresolved = render_step_parameters({"job_id": "{{unpack_out.job_id}}"}, {"unpack_out": out})
    assert params == {"job_id": "abc-123"} and unresolved == []


def test_render_json_path_unresolved():
    params, unresolved = render_step_parameters({"job_id": "{{unpack_out.job_id}}"}, {"unpack_out": '{"total": 1}'})
    assert unresolved == ["unpack_out.job_id"]


# ---------- ttl 本体加载 ----------

def test_doc_pipeline_ontology_loads():
    engine = OntologyEngine(TTL, iri="http://sola.local/ontology/doc-pipeline")
    steps = engine.get_process_steps(DOC_PIPELINE_IRI)
    assert len(steps) == 12


def test_doc_pipeline_steps_order_and_tools():
    engine = OntologyEngine(TTL, iri="http://sola.local/ontology/doc-pipeline")
    steps = engine.get_process_steps(DOC_PIPELINE_IRI)
    # 顺序 1..12
    for i, s in enumerate(steps, start=1):
        assert s["step_order"] == i if "step_order" in s else True
    actions = [s["action"] for s in steps]
    assert actions.count("user_input") == 4
    tools = [s["tool"] for s in steps if s["action"] == "tool"]
    assert tools == [
        "archive_unpack", "archive_unpack", "file_sort_rename", "file_sort_rename",
        "batch_parse", "batch_extract", "batch_parse", "pipeline_finalize",
    ]
    # 参数模板引用 job_id JSON 路径
    unpack_retry = next(s for s in steps if s["tool"] == "archive_unpack" and "job_id" in str(s["parameter_template"]))
    assert "{{unpack_out.job_id}}" in json.dumps(unpack_retry["parameter_template"], ensure_ascii=False)
