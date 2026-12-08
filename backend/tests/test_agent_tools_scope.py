"""工具作用域（scope）回归测试。

覆盖：
- matcher 在自由对话匹配中排除 ontology 作用域工具
- 生成器工具上下文包含优先复用工具与通用工具清单
- 内置三重一大审计工具均声明为 ontology 作用域
"""

import os
import sys
from unittest.mock import MagicMock

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.agent_tools import matcher
from src.agent_tools.builtins import BUILTIN_TOOLS
from src.ontology.generator import _build_tools_context


def _fake_tool(tool_id: str, scope: str, keywords: str) -> MagicMock:
    tool = MagicMock()
    tool.tool_id = tool_id
    tool.scope = scope
    tool.trigger_keywords = keywords
    tool.trigger_patterns = []
    tool.runtime_config = {}
    tool.priority = 1
    return tool


@pytest.mark.asyncio
async def test_match_tools_excludes_ontology_scope(monkeypatch):
    general_tool = _fake_tool("document_parse", "general", "审计,文件,解析")
    onto_tool = _fake_tool("internal_flow_tool", "ontology", "审计,三重一大,文件分拣")

    async def fake_list_active(db, domain=None, scope=None):
        return [general_tool, onto_tool]

    monkeypatch.setattr(matcher, "list_active_tools", fake_list_active)
    result = await matcher.match_tools(None, "审计文件分拣")
    ids = [t.tool_id for t in result]
    assert "document_parse" in ids
    assert "internal_flow_tool" not in ids


def test_build_tools_context_includes_selected_and_general():
    selected = [
        MagicMock(
            tool_id="document_parse",
            name="文档解析",
            description="解析PDF/Word提取文本",
            parameters={"type": "object", "properties": {"file_path": {"type": "string"}}},
        )
    ]
    general = [MagicMock(tool_id="web_search", name="网页搜索")]
    ctx = _build_tools_context(general, selected)
    assert "document_parse" in ctx
    assert "web_search" in ctx
    assert "优先复用" in ctx
    assert "占位工具名" in ctx


def test_builtin_tools_scope_composition():
    # 37 个内置工具（2026-08-10 新增 SQL 工具族：sql_translate/sql_guard/nl2sql）
    assert len(BUILTIN_TOOLS) == 37
    ontology_tools = [t for t in BUILTIN_TOOLS if t.get("scope") == "ontology"]
    # 2026-08-18：5 个核心批处理工具改为 doc-pipeline 本体专属
    # （archive_unpack/file_sort_rename/batch_parse/batch_extract/pipeline_finalize），
    # 自由对话不再加载；task_manage 保持 general（任务进度查询）
    assert len(ontology_tools) == 5
    for t in ontology_tools:
        assert t["scope"] == "ontology", t["tool_id"]
        assert t.get("bound_ontology") == "doc-pipeline", t["tool_id"]
    general_tools = [t for t in BUILTIN_TOOLS if t.get("scope") != "ontology"]
    assert len(general_tools) == 32
    for t in general_tools:
        assert "scope" not in t or t["scope"] == "general", t["tool_id"]
        assert "bound_ontology" not in t or not t["bound_ontology"], t["tool_id"]
