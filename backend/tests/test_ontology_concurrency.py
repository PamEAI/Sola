"""本体论模块并发与压力回归测试。

验证：
- 同一 session 的并发执行会被锁拦截
- 多个 session 可并发执行/恢复
- OntologyEngineCache 在高并发下只加载一次
"""

import asyncio
import os
import sys
import tempfile
from unittest.mock import patch

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

from src.db.base import Base
from src.db import models  # noqa: F401
from src.db.engine import async_session_maker as default_session_maker
from src.db.models import AgentTool, User, Document
from src.ontology.engine import OntologyEngineCache
from src.ontology.planner import build_plan
from src.ontology.fsm import run_plan_fsm_stream, load_fsm_state


class FakeAIMessage:
    def __init__(self, content: str):
        self.content = content


class FakeChatModel:
    async def ainvoke(self, messages):
        return FakeAIMessage("整体风险等级：中。建议关注付款周期。")


async def _create_test_db():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    return async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def _seed_data(db):
    user = User(username="test", hashed_password="x", role="admin", is_active=True)
    db.add(user)

    document_parse = AgentTool(
        tool_id="document_parse",
        name="文档解析",
        description="解析文档",
        trigger_keywords="解析",
        implementation_type="function",
        task_type="parse",
        parameters={
            "type": "object",
            "properties": {
                "file_path": {"type": "string"},
                "enable_ocr": {"type": "boolean", "default": True},
                "enable_table": {"type": "boolean", "default": True},
            },
            "required": ["file_path"],
        },
        runtime_config={"module": "src.tools.document_parse", "function": "document_parse"},
        is_builtin=True,
        status="active",
        priority=1,
    )

    contract_review = AgentTool(
        tool_id="contract-risk-review",
        name="合同风险审查",
        description="审查合同风险",
        trigger_keywords="合同,审查",
        implementation_type="prompt",
        task_type="extract",
        instructions="你是一名合同审查助手。请根据合同文本输出风险等级、风险点、缺失条款和总结建议。",
        parameters={
            "type": "object",
            "properties": {
                "contract_text": {"type": "string"},
                "dimension": {"type": "string", "default": "全部"},
            },
            "required": ["contract_text"],
        },
        is_builtin=True,
        status="active",
        priority=10,
    )

    db.add(document_parse)
    db.add(contract_review)
    await db.commit()
    return user


async def _make_test_document(db, user_id: str) -> str:
    with tempfile.NamedTemporaryFile(mode="w", suffix=".txt", delete=False, encoding="utf-8") as f:
        f.write("本合同由甲方与乙方签订，合同金额人民币壹拾万元整，付款周期为30天。")
        path = f.name

    doc = Document(
        user_id=user_id,
        filename="contract.txt",
        file_path=path,
        file_size=os.path.getsize(path),
        file_type="TXT",
        source="agent_chat",
    )
    db.add(doc)
    await db.commit()
    await db.refresh(doc)
    return path


@pytest.mark.asyncio
async def test_session_lock_prevents_concurrent_execution():
    """同一 session 并发启动时，第二个请求应被锁拒绝。"""
    session_maker = await _create_test_db()
    import src.db.engine
    import src.agent_tools.executor

    original_maker = default_session_maker
    src.db.engine.async_session_maker = session_maker
    src.agent_tools.executor.async_session_maker = session_maker

    async def _slow_impl(*args, **kwargs):
        yield {"type": "content", "content": "start"}
        await asyncio.sleep(0.5)
        yield {"type": "final"}

    try:
        async with session_maker() as db:
            await _seed_data(db)
            session_id = "lock_test_session"

            with patch("src.ontology.fsm._run_plan_fsm_stream_impl", _slow_impl):
                results = await asyncio.gather(
                    _collect_stream(run_plan_fsm_stream(db, session_id)),
                    _collect_stream(run_plan_fsm_stream(db, session_id)),
                )

            # 一个成功开始，另一个被锁拒绝
            assert any("start" in str(c.get("content", "")) for c in results[0])
            assert any("正在执行中" in str(c.get("content", "")) for c in results[1]) or \
                   any("正在执行中" in str(c.get("content", "")) for c in results[0])
    finally:
        src.db.engine.async_session_maker = original_maker
        src.agent_tools.executor.async_session_maker = original_maker


async def _collect_stream(agen):
    chunks = []
    async for chunk in agen:
        chunks.append(chunk)
    return chunks


@pytest.mark.asyncio
async def test_concurrent_multi_session_fsm_recovery():
    """多个 session 同时暂停、同时恢复，互不干扰。"""
    session_maker = await _create_test_db()
    import src.db.engine
    import src.agent_tools.executor

    original_maker = default_session_maker
    src.db.engine.async_session_maker = session_maker
    src.agent_tools.executor.async_session_maker = session_maker

    try:
        async with session_maker() as db:
            user = await _seed_data(db)
            file_path = await _make_test_document(db, user.id)

            ontology_path = os.path.join(
                os.path.dirname(os.path.dirname(__file__)),
                "src", "ontology", "data", "contract_review.ttl",
            )
            engine = OntologyEngineCache.get(ontology_path)
            plan = build_plan(
                query="帮我审查这份采购合同的风险",
                process_iri="http://sola.local/ontology/contract-review#ContractReviewFlow",
                engine=engine,
                initial_context={"file_path": file_path},
            )

            session_ids = [f"concurrent_session_{i}" for i in range(3)]

            async def _run_session_lifecycle(sid: str):
                # 每个 session 使用独立的 DB session，避免并发冲突
                async with session_maker() as db:
                    chunks = []
                    async for chunk in run_plan_fsm_stream(db, sid, plan=plan, model=FakeChatModel()):
                        chunks.append(chunk)
                    assert any(c["type"] == "form" for c in chunks), f"{sid} 应暂停在表单步骤"

                async with session_maker() as db:
                    fsm = await load_fsm_state(db, sid)
                    assert fsm and fsm.status == "waiting_input", f"{sid} 状态应为 waiting_input"

                async with session_maker() as db:
                    chunks2 = []
                    async for chunk in run_plan_fsm_stream(db, sid, user_input="财务风险", model=FakeChatModel()):
                        chunks2.append(chunk)
                    assert any(c["type"] == "final" for c in chunks2), f"{sid} 应完成执行"

                async with session_maker() as db:
                    fsm = await load_fsm_state(db, sid)
                    assert fsm and fsm.status == "completed", f"{sid} 状态应为 completed"

            await asyncio.gather(*[_run_session_lifecycle(sid) for sid in session_ids])
    finally:
        src.db.engine.async_session_maker = original_maker
        src.agent_tools.executor.async_session_maker = original_maker


@pytest.mark.asyncio
async def test_concurrent_ontology_engine_cache_loads_once():
    """高并发加载同一本体，缓存只应实际加载一次。"""
    ontology_path = os.path.join(
        os.path.dirname(os.path.dirname(__file__)),
        "src", "ontology", "data", "contract_review.ttl",
    )
    # 清理缓存，确保本次测试从 0 开始
    OntologyEngineCache.invalidate(ontology_path)

    from src.ontology.metrics import get_metrics
    before_loads = get_metrics().engine_cache_loads
    before_hits = get_metrics().engine_cache_hits

    engines = await asyncio.gather(*[
        OntologyEngineCache.aget(ontology_path)
        for _ in range(20)
    ])

    assert all(e is engines[0] for e in engines), "所有并发请求应返回同一引擎实例"
    assert get_metrics().engine_cache_loads == before_loads + 1, "应只加载一次"
    assert get_metrics().engine_cache_hits == before_hits + 19, "其余 19 次应为缓存命中"

    # 再次访问应全部命中
    before_hits2 = get_metrics().engine_cache_hits
    await asyncio.gather(*[OntologyEngineCache.aget(ontology_path) for _ in range(10)])
    assert get_metrics().engine_cache_hits == before_hits2 + 10
