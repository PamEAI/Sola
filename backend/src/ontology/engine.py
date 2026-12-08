"""Owlready2 本体引擎封装。

提供本体的加载、推理、SPARQL 查询等能力。PoC 阶段默认不强制调用外部
Java 推理器（HermiT），避免环境依赖；可通过配置开启。
"""

import asyncio
import io
import json
import logging
import os
from typing import Any, Optional

import rdflib
from owlready2 import (
    World,
    get_ontology,
    sync_reasoner,
    OwlReadyJavaError,
)

from src.ontology.metrics import get_metrics
from src.ontology.concurrency import get_load_semaphore
from src.ontology.retry import run_with_retry

logger = logging.getLogger(__name__)

DEFAULT_IRI = "http://sola.local/ontology/contract-review"
DEFAULT_FILE = "contract_review.ttl"


def _local_name(iri: str) -> str:
    """从 IRI 中提取本地名称（支持 # 或 / 分隔）。"""
    if "#" in iri:
        return iri.split("#")[-1]
    if "/" in iri:
        return iri.rsplit("/", 1)[-1]
    return iri


class OntologyEngine:
    """封装单个本体的查询与推理操作。

    每个引擎实例使用独立的 `World`，避免并发修改冲突。
    生产环境中建议对引擎实例加锁或按请求创建短生命周期实例。
    """

    def __init__(self, file_path: str, iri: Optional[str] = None, enable_reasoning: bool = False):
        self.file_path = file_path
        self.iri = iri or DEFAULT_IRI
        self.enable_reasoning = enable_reasoning
        self._world: Optional[World] = None
        self._onto: Optional[Any] = None
        self._load()

    def _load(self) -> None:
        if not os.path.exists(self.file_path):
            raise FileNotFoundError(f"本体文件不存在: {self.file_path}")

        self._world = World()
        if self.file_path.lower().endswith(".ttl"):
            # Owlready2 不直接支持 Turtle，先用 rdflib 转换为 RDF/XML 再加载
            g = rdflib.Graph()
            g.parse(self.file_path, format="turtle")

            # 若调用方未显式指定 IRI，从 Turtle 中自动提取本体 IRI
            if self.iri == DEFAULT_IRI:
                detected = self._detect_ontology_iri(g)
                if detected:
                    self.iri = detected

            xml_data = g.serialize(format="xml")
            self._onto = self._world.get_ontology(self.iri).load(fileobj=io.BytesIO(xml_data.encode("utf-8")))
        else:
            self._onto = self._world.get_ontology(self.file_path).load()

        if self.enable_reasoning:
            self._run_reasoner()

    @staticmethod
    def _detect_ontology_iri(g: rdflib.Graph) -> Optional[str]:
        """从 rdflib Graph 中提取第一个 owl:Ontology 的 IRI。"""
        OWL = rdflib.OWL
        RDF = rdflib.RDF
        for s in g.subjects(RDF.type, OWL.Ontology):
            if isinstance(s, rdflib.URIRef):
                return str(s)
        return None

    def _run_reasoner(self) -> None:
        try:
            with self._onto:
                sync_reasoner(self._world)
            logger.info("Owlready2 推理完成")
        except OwlReadyJavaError as e:
            logger.warning(f"推理器需要 Java 运行时，当前环境不可用: {e}")
        except Exception as e:
            logger.warning(f"本体推理失败（已跳过）: {e}")

    def sparql(self, query: str, error_on_undefined_entities: bool = False) -> list[list[Any]]:
        """执行 SPARQL 查询并返回结果列表。"""
        if self._world is None:
            raise RuntimeError("本体未加载")
        return list(self._world.sparql(query, error_on_undefined_entities=error_on_undefined_entities))

    def get_process_steps(self, process_iri: str) -> list[dict]:
        """查询指定审查流程下的所有步骤，按 stepOrder 排序。"""
        query = f"""
        PREFIX : <{self.iri}#>
        SELECT ?step ?order ?action ?tool ?param ?default ?output ?desc ?formType ?options ?validation
        WHERE {{
            <{process_iri}> a :ReviewProcess .
            <{process_iri}> :hasStep ?step .
            ?step :stepOrder ?order .
            OPTIONAL {{ ?step :action ?action }}
            OPTIONAL {{ ?step :usesTool ?tool }}
            OPTIONAL {{ ?step :hasParameter ?param }}
            OPTIONAL {{ ?step :defaultValue ?default }}
            OPTIONAL {{ ?step :outputVar ?output }}
            OPTIONAL {{ ?step :stepDescription ?desc }}
            OPTIONAL {{ ?step :formType ?formType }}
            OPTIONAL {{ ?step :options ?options }}
            OPTIONAL {{ ?step :validation ?validation }}
        }}
        ORDER BY ?order
        """
        rows = self.sparql(query)
        steps = []
        for row in rows:
            step_iri = self._resolve_step_iri(str(row[0]) if row[0] else "")
            action = str(row[2]) if row[2] else "tool"
            param_raw = str(row[4]) if row[4] else "{}"
            try:
                parameter_template = json.loads(param_raw)
            except Exception:
                parameter_template = {}
            options_raw = str(row[9]) if row[9] else "[]"
            try:
                options = json.loads(options_raw)
            except Exception:
                options = []
            validation_raw = str(row[10]) if row[10] else "{}"
            try:
                validation = json.loads(validation_raw)
            except Exception:
                validation = {}

            steps.append({
                "step_iri": step_iri,
                "step_name": _local_name(step_iri),
                "order": int(row[1]) if row[1] is not None else 0,
                "action": action,
                "tool": str(row[3]) if row[3] else "",
                "parameter_template": parameter_template,
                "default_value": str(row[5]) if row[5] else None,
                "output_var": str(row[6]) if row[6] else f"step_{len(steps)}_output",
                "description": str(row[7]) if row[7] else "",
                "form_type": str(row[8]) if row[8] else ("select" if action == "user_input" else None),
                "options": options,
                "validation": validation,
            })
        return steps

    def _resolve_step_iri(self, raw: str) -> str:
        """将 Owlready2 SPARQL 返回的 IRI 归一化为完整 IRI。"""
        if raw.startswith("http://") or raw.startswith("https://"):
            return raw
        if "." in raw:
            # 形如 "prefix.localName" 的 qname 表示
            local = raw.split(".", 1)[1]
            return f"{self.iri}#{local}"
        return raw

    def reload(self) -> None:
        """重新加载本体文件。用于本体维护后的热更新。"""
        self._load()

    def get_default_process_iri(self) -> Optional[str]:
        """返回本体中第一个 ReviewProcess 个体的 IRI，作为默认流程。"""
        if self._onto is None:
            return None
        ns = self._onto.get_namespace(self.iri + "#")
        review_process = ns.ReviewProcess if hasattr(ns, "ReviewProcess") else None
        if review_process is None:
            return None
        for ind in self._onto.individuals():
            if review_process in ind.is_a:
                return ind.iri
        return None


class OntologyEngineCache:
    """带 TTL 与并发锁的全局引擎缓存。

    生产级改进：
    - 每个 key 使用独立 asyncio.Lock，防止并发加载同一引擎。
    - 记录缓存时间与 TTL，过期后重新加载。
    - 提供同步 `get`（兼容旧代码）与异步 `aget`（推荐，不阻塞事件循环）。
    """

    _engines: dict[str, tuple[OntologyEngine, float]] = {}
    _locks: dict[str, asyncio.Lock] = {}
    _default_ttl: float = 300.0

    @classmethod
    def _key(cls, file_path: str, iri: Optional[str]) -> str:
        return f"{iri or DEFAULT_IRI}::{file_path}"

    @classmethod
    def _get_lock(cls, key: str) -> asyncio.Lock:
        if key not in cls._locks:
            cls._locks[key] = asyncio.Lock()
        return cls._locks[key]

    @classmethod
    def get(cls, file_path: str, iri: Optional[str] = None) -> OntologyEngine:
        """同步获取引擎（兼容旧代码，首次加载会阻塞事件循环）。"""
        key = cls._key(file_path, iri)
        cached = cls._engines.get(key)
        now = asyncio.get_event_loop().time()
        if cached and now - cached[1] < cls._default_ttl:
            return cached[0]
        engine = OntologyEngine(file_path, iri)
        cls._engines[key] = (engine, now)
        return engine

    @classmethod
    async def aget(cls, file_path: str, iri: Optional[str] = None) -> OntologyEngine:
        """异步获取引擎，使用线程加载避免阻塞事件循环，并保证并发安全。"""
        key = cls._key(file_path, iri)
        lock = cls._get_lock(key)
        async with lock:
            cached = cls._engines.get(key)
            now = asyncio.get_event_loop().time()
            if cached and now - cached[1] < cls._default_ttl:
                get_metrics().inc("engine_cache_hits")
                return cached[0]
            get_metrics().inc("engine_cache_loads")
            sem = get_load_semaphore()
            async with sem:
                engine = await run_with_retry(
                    asyncio.to_thread,
                    OntologyEngine,
                    file_path,
                    iri,
                    max_attempts=3,
                    delay=0.5,
                    backoff=2.0,
                    exceptions=(Exception,),
                    predicate=lambda e: not isinstance(e, FileNotFoundError),
                )
            cls._engines[key] = (engine, now)
            logger.info(f"Ontology engine loaded and cached: {key}")
            return engine

    @classmethod
    def invalidate(cls, file_path: str, iri: Optional[str] = None) -> None:
        key = cls._key(file_path, iri)
        cls._engines.pop(key, None)
        logger.info(f"Ontology engine cache invalidated: {key}")

    @classmethod
    async def ainvalidate(cls, file_path: str, iri: Optional[str] = None) -> None:
        cls.invalidate(file_path, iri)
