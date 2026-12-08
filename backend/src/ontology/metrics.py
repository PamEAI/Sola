"""本体论模块的监控指标。

同时维护轻量级内存计数器（供 /api/v2/admin/ontology-metrics 查询）与
prometheus-client 计数器（供 /metrics 端点暴露）。当 prometheus-client 未安装时，
自动回退到纯内存计数器。
"""

from dataclasses import dataclass, field
from typing import Any

try:
    from prometheus_client import Counter, generate_latest, CONTENT_TYPE_LATEST

    _PROMETHEUS_AVAILABLE = True
except ImportError:  # pragma: no cover
    _PROMETHEUS_AVAILABLE = False


# prometheus-client 计数器在模块导入时注册一次，避免多次实例化导致重复注册。
_PROM_COUNTERS: dict[str, Any] = {}
if _PROMETHEUS_AVAILABLE:
    for _name, _description in [
        ("fsm_started", "Number of FSM executions started"),
        ("fsm_completed", "Number of FSM executions completed"),
        ("fsm_failed", "Number of FSM executions failed"),
        ("fsm_waiting_input", "Number of FSM executions waiting for user input"),
        ("maintenance_proposed", "Number of ontology maintenance proposals generated"),
        ("maintenance_applied", "Number of ontology maintenance changes applied"),
        ("maintenance_reverted", "Number of ontology maintenance changes reverted"),
        ("engine_cache_hits", "Number of ontology engine cache hits"),
        ("engine_cache_loads", "Number of ontology engine cache loads"),
    ]:
        _metric_name = f"ontology_{_name}_total"
        _PROM_COUNTERS[_name] = Counter(_metric_name, _description)


@dataclass
class OntologyMetrics:
    fsm_started: int = 0
    fsm_completed: int = 0
    fsm_failed: int = 0
    fsm_waiting_input: int = 0
    maintenance_proposed: int = 0
    maintenance_applied: int = 0
    maintenance_reverted: int = 0
    engine_cache_hits: int = 0
    engine_cache_loads: int = 0

    def inc(self, name: str, value: int = 1) -> None:
        """同时递增内存计数器与 Prometheus 计数器（如果可用）。"""
        if not hasattr(self, name):
            return
        setattr(self, name, getattr(self, name) + value)
        counter = _PROM_COUNTERS.get(name)
        if counter is not None:
            counter.inc(value)

    def to_dict(self) -> dict[str, Any]:
        return {
            "ontology_fsm_started_total": self.fsm_started,
            "ontology_fsm_completed_total": self.fsm_completed,
            "ontology_fsm_failed_total": self.fsm_failed,
            "ontology_fsm_waiting_input_total": self.fsm_waiting_input,
            "ontology_maintenance_proposed_total": self.maintenance_proposed,
            "ontology_maintenance_applied_total": self.maintenance_applied,
            "ontology_maintenance_reverted_total": self.maintenance_reverted,
            "ontology_engine_cache_hits_total": self.engine_cache_hits,
            "ontology_engine_cache_loads_total": self.engine_cache_loads,
        }

    def prometheus_format(self) -> tuple[bytes, str]:
        """返回 Prometheus exposition 格式数据与 Content-Type。"""
        if _PROMETHEUS_AVAILABLE:
            return generate_latest(), CONTENT_TYPE_LATEST
        # 未安装 prometheus-client 时返回空指标
        return b"", "text/plain; charset=utf-8"


# 全局单例
_metrics = OntologyMetrics()


def get_metrics() -> OntologyMetrics:
    return _metrics
