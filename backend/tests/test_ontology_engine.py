"""本体引擎与缓存回归测试。"""

import asyncio
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.ontology.engine import OntologyEngine, OntologyEngineCache


@pytest.fixture
def contract_ontology_path():
    return os.path.join(
        os.path.dirname(os.path.dirname(__file__)),
        "src", "ontology", "data", "contract_review.ttl",
    )


@pytest.fixture
def procurement_ontology_path():
    return os.path.join(
        os.path.dirname(os.path.dirname(__file__)),
        "src", "ontology", "data", "procurement_review.ttl",
    )


@pytest.mark.asyncio
async def test_engine_loads_steps(contract_ontology_path: str):
    engine = OntologyEngine(contract_ontology_path)
    steps = engine.get_process_steps(
        "http://sola.local/ontology/contract-review#ContractReviewFlow"
    )
    assert len(steps) == 3
    assert steps[0]["action"] == "tool"
    assert steps[1]["action"] == "user_input"
    assert steps[2]["action"] == "tool"


@pytest.mark.asyncio
async def test_cache_aget_and_invalidate(contract_ontology_path: str):
    namespace = "http://sola.local/ontology/contract-review"
    engine1 = await OntologyEngineCache.aget(contract_ontology_path, namespace)
    engine2 = await OntologyEngineCache.aget(contract_ontology_path, namespace)
    assert engine1 is engine2
    OntologyEngineCache.invalidate(contract_ontology_path, namespace)
    engine3 = await OntologyEngineCache.aget(contract_ontology_path, namespace)
    assert engine3 is not engine1


@pytest.mark.asyncio
async def test_procurement_engine_loads_steps(procurement_ontology_path: str):
    engine = OntologyEngine(procurement_ontology_path)
    steps = engine.get_process_steps(
        "http://sola.local/ontology/procurement-review#ProcurementReviewFlow"
    )
    assert len(steps) == 4
    assert steps[0]["action"] == "tool"
    assert steps[1]["action"] == "user_input"
    assert steps[2]["action"] == "tool"
    assert steps[3]["action"] == "tool"
