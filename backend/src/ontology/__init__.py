"""SoLa 本体论驱动 Agent 模块。"""

from src.ontology.engine import OntologyEngine, OntologyEngineCache
from src.ontology.storage import ensure_builtin_ontology, get_builtin_ontology_path
from src.ontology.classifier import classify_query, classify_query_async, resolve_ontology_process, QueryClass
from src.ontology.planner import build_plan
from src.ontology.executor import execute_plan_stream
from src.ontology.fsm import (
    run_plan_fsm_stream,
    load_fsm_state,
    save_fsm_state,
    clear_fsm_state,
    FSMContext,
)

__all__ = [
    "OntologyEngine",
    "OntologyEngineCache",
    "ensure_builtin_ontology",
    "get_builtin_ontology_path",
    "classify_query",
    "classify_query_async",
    "resolve_ontology_process",
    "QueryClass",
    "build_plan",
    "execute_plan_stream",
    "run_plan_fsm_stream",
    "load_fsm_state",
    "save_fsm_state",
    "clear_fsm_state",
    "FSMContext",
]
