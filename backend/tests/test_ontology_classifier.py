"""查询分类器回归测试。"""

import pytest

import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from unittest.mock import AsyncMock, MagicMock

from src.config import settings
from src.ontology.classifier import classify_query, resolve_ontology_process, QueryClass, classify_query_async
from src.ontology.llm_classifier import _extract_json, classify_with_llm


@pytest.mark.parametrize("query", ["你好", "Hello", "谢谢", "今天天气怎么样"])
def test_simple_queries(query: str):
    assert classify_query(query) == QueryClass.SIMPLE


@pytest.mark.parametrize("query", ["帮我审查这份采购合同", "审核服务合同风险", "流程怎么走"])
def test_complex_queries(query: str):
    assert classify_query(query) == QueryClass.COMPLEX


@pytest.mark.parametrize("query", ["解析这个PDF", "提取合同金额", "总结文档"])
def test_medium_queries(query: str):
    assert classify_query(query) == QueryClass.MEDIUM


def test_resolve_contract_process():
    assert resolve_ontology_process("帮我审查采购合同") is not None
    assert "ContractReviewFlow" in resolve_ontology_process("服务合同审核")


def test_resolve_procurement_process():
    iri = resolve_ontology_process("帮我审查这份采购订单")
    assert iri is not None
    assert "ProcurementReviewFlow" in iri
    assert "procurement-review" in iri


def test_resolve_unknown_process():
    assert resolve_ontology_process("今天天气") is None


@pytest.mark.parametrize("raw,expected", [
    ('{"query_class":"complex","confidence":0.9}', {"query_class":"complex","confidence":0.9}),
    ('```json\n{"query_class":"simple","confidence":1.0}\n```', {"query_class":"simple","confidence":1.0}),
    ('some text {"query_class":"medium"} more', {"query_class":"medium"}),
    ('invalid', {}),
])
def test_extract_json(raw: str, expected: dict):
    assert _extract_json(raw) == expected


@pytest.mark.asyncio
async def test_llm_classifier_disabled(monkeypatch):
    monkeypatch.setattr(settings, "llm_classifier_enabled", False)
    qc, iri = await classify_with_llm("帮我审查这份采购合同", db=None)
    assert qc == QueryClass.COMPLEX
    assert "ProcurementReviewFlow" in (iri or "")


@pytest.mark.asyncio
async def test_llm_classifier_simple_bypasses_llm(monkeypatch):
    monkeypatch.setattr(settings, "llm_classifier_enabled", True)
    model = AsyncMock()
    qc, iri = await classify_with_llm("你好", None, model=model)
    assert qc == QueryClass.SIMPLE
    assert iri is None
    model.ainvoke.assert_not_called()


@pytest.mark.asyncio
async def test_llm_classifier_complex_with_process_iri(monkeypatch):
    monkeypatch.setattr(settings, "llm_classifier_enabled", True)
    monkeypatch.setattr(settings, "llm_classifier_threshold", 0.7)
    response = MagicMock()
    response.content = '{"query_class":"complex","process_iri":"http://sola.local/ontology/contract-review#ContractReviewFlow","confidence":0.95}'
    model = AsyncMock()
    model.ainvoke.return_value = response
    qc, iri = await classify_with_llm("审查这份服务合同", None, model=model)
    assert qc == QueryClass.COMPLEX
    assert "ContractReviewFlow" in (iri or "")


@pytest.mark.asyncio
async def test_llm_classifier_low_confidence_falls_back(monkeypatch):
    monkeypatch.setattr(settings, "llm_classifier_enabled", True)
    monkeypatch.setattr(settings, "llm_classifier_threshold", 0.8)
    response = MagicMock()
    response.content = '{"query_class":"complex","confidence":0.6}'
    model = AsyncMock()
    model.ainvoke.return_value = response
    qc, iri = await classify_with_llm("帮我审查这份采购合同", None, model=model)
    # 置信度不足，降级到规则分类器
    assert qc == QueryClass.COMPLEX
    assert "ProcurementReviewFlow" in (iri or "")


@pytest.mark.asyncio
async def test_llm_classifier_exception_falls_back(monkeypatch):
    monkeypatch.setattr(settings, "llm_classifier_enabled", True)
    model = AsyncMock()
    model.ainvoke.side_effect = RuntimeError("模型异常")
    qc, iri = await classify_with_llm("帮我审查这份采购合同", None, model=model)
    assert qc == QueryClass.COMPLEX
    assert "ProcurementReviewFlow" in (iri or "")


@pytest.mark.asyncio
async def test_classify_query_async_uses_llm_when_enabled(monkeypatch):
    monkeypatch.setattr(settings, "llm_classifier_enabled", True)
    monkeypatch.setattr(settings, "llm_classifier_threshold", 0.7)
    response = MagicMock()
    response.content = '{"query_class":"complex","process_iri":"http://sola.local/ontology/procurement-review#ProcurementReviewFlow","confidence":0.95}'
    model = AsyncMock()
    model.ainvoke.return_value = response
    qc, iri = await classify_query_async("审查这份采购订单", None, model=model)
    assert qc == QueryClass.COMPLEX
    assert "ProcurementReviewFlow" in (iri or "")
