"""本体论驱动 Agent PoC 自测脚本（含 FSM 人机协作）。

不依赖 Docker/PostgreSQL，使用 SQLite 内存数据库验证：
- 本体加载与步骤检索
- 执行计划生成（含 user_input 步骤）
- FSM 暂停、用户输入、恢复执行全流程
"""

import asyncio
import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

from src.db.base import Base
from src.db import models  # noqa: F401
from src.db.engine import async_session_maker as default_session_maker
from src.db.models import AgentTool, User, Document
from src.ontology.engine import OntologyEngine
from src.ontology.planner import build_plan
from src.ontology.fsm import run_plan_fsm_stream, load_fsm_state


class FakeAIMessage:
    def __init__(self, content: str):
        self.content = content


class FakeChatModel:
    async def ainvoke(self, messages):
        return FakeAIMessage("整体风险等级：中。未发现重大违约条款。建议关注付款周期。")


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


import pytest

@pytest.mark.asyncio
async def test_ontology_poc_end_to_end():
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
            engine = OntologyEngine(ontology_path)
            plan = build_plan(
                query="帮我审查这份采购合同的风险",
                process_iri="http://sola.local/ontology/contract-review#ContractReviewFlow",
                engine=engine,
                initial_context={"file_path": file_path},
            )

            steps = plan["steps"]
            assert len(steps) == 3, f"期望 3 步，实际 {len(steps)}"
            assert steps[0]["tool"] == "document_parse"
            assert steps[1]["action"] == "user_input"
            assert steps[2]["tool"] == "contract-risk-review"

            session_id = "test_session_001"

            # 第一轮：执行到 user_input 暂停
            first_chunks = []
            async for chunk in run_plan_fsm_stream(db, session_id, plan=plan, model=FakeChatModel()):
                first_chunks.append(chunk)

            form_chunks = [c for c in first_chunks if c["type"] == "form"]
            assert len(form_chunks) == 1, "应在选择维度步骤暂停并返回 form 消息"
            assert form_chunks[0]["form_type"] == "select"

            fsm = await load_fsm_state(db, session_id)
            assert fsm.status == "waiting_input"

            # 第二轮：用户选择维度后恢复
            second_chunks = []
            async for chunk in run_plan_fsm_stream(
                db, session_id, user_input="财务风险", model=FakeChatModel()
            ):
                second_chunks.append(chunk)

            assert any(c["type"] == "final" for c in second_chunks)
            assert any("风险" in str(c.get("content", "")) for c in second_chunks if c["type"] == "content")

            fsm = await load_fsm_state(db, session_id)
            assert fsm.status == "completed"

            print("PoC ontology integration test passed")
    finally:
        src.db.engine.async_session_maker = original_maker
        src.agent_tools.executor.async_session_maker = original_maker


if __name__ == "__main__":
    asyncio.run(test_ontology_poc_end_to_end())
