"""本体论监控指标回归测试。"""

import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.ontology.metrics import OntologyMetrics, get_metrics


def test_in_memory_counters():
    m = OntologyMetrics()
    m.inc("fsm_started")
    m.inc("fsm_started", 2)
    m.inc("engine_cache_hits")
    assert m.fsm_started == 3
    assert m.engine_cache_hits == 1


def test_inc_ignores_unknown_name():
    m = OntologyMetrics()
    m.inc("not_a_real_metric", 10)
    assert m.fsm_started == 0


def test_to_dict_prefixes():
    m = OntologyMetrics()
    m.inc("maintenance_applied")
    data = m.to_dict()
    assert "ontology_maintenance_applied_total" in data
    assert data["ontology_maintenance_applied_total"] == 1


def test_global_metrics_singleton():
    before = get_metrics().fsm_failed
    get_metrics().inc("fsm_failed")
    assert get_metrics().fsm_failed == before + 1
