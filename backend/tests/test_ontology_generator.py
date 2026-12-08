"""本体生成器回归测试（自然语言生成新业务本体）。"""

import asyncio
import os
import sys
import tempfile
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import pytest
from sqlalchemy import select
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession

from src.db.base import Base
from src.db import models  # noqa: F401
from src.db.models import Ontology, OntologyChange, User
from src.ontology.generator import generate_ontology_from_description


VALID_TTL = """@prefix : <http://sola.local/ontology/finance-audit#> .
@prefix owl: <http://www.w3.org/2002/07/owl#> .
@prefix rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .
@prefix xml: <http://www.w3.org/XML/1998/namespace> .
@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .

<http://sola.local/ontology/finance-audit> rdf:type owl:Ontology ;
    rdfs:label "财务审计" ;
    owl:versionInfo "1.0.0" .

:ReviewProcess rdf:type owl:Class .
:ReviewStep rdf:type owl:Class .
:hasStep rdf:type owl:ObjectProperty ; rdfs:domain :ReviewProcess ; rdfs:range :ReviewStep .
:stepOrder rdf:type owl:DatatypeProperty ; rdfs:domain :ReviewStep ; rdfs:range xsd:integer .
:action rdf:type owl:DatatypeProperty ; rdfs:domain :ReviewStep ; rdfs:range xsd:string .
:usesTool rdf:type owl:DatatypeProperty ; rdfs:domain :ReviewStep ; rdfs:range xsd:string .
:hasParameter rdf:type owl:DatatypeProperty ; rdfs:domain :ReviewStep ; rdfs:range xsd:string .
:outputVar rdf:type owl:DatatypeProperty ; rdfs:domain :ReviewStep ; rdfs:range xsd:string .
:stepDescription rdf:type owl:DatatypeProperty ; rdfs:domain :ReviewStep ; rdfs:range xsd:string .
:formType rdf:type owl:DatatypeProperty ; rdfs:domain :ReviewStep ; rdfs:range xsd:string .
:options rdf:type owl:DatatypeProperty ; rdfs:domain :ReviewStep ; rdfs:range xsd:string .

:FinanceAuditFlow rdf:type owl:NamedIndividual , :ReviewProcess ;
    rdfs:label "财务审计流程" ;
    :hasStep :ParseReportStep , :SelectDimensionStep , :AuditRiskStep .

:ParseReportStep rdf:type owl:NamedIndividual , :ReviewStep ;
    rdfs:label "解析审计报告" ;
    :stepOrder 1 ;
    :action "tool" ;
    :usesTool "document_parse" ;
    :hasParameter '{"file_path": "{{file_path}}"}' ;
    :outputVar "parsed_text" ;
    :stepDescription "解析上传的审计报告" .

:SelectDimensionStep rdf:type owl:NamedIndividual , :ReviewStep ;
    rdfs:label "选择审计维度" ;
    :stepOrder 2 ;
    :action "user_input" ;
    :formType "select" ;
    :options '[{"value": "合规性", "label": "合规性"}, {"value": "财务风险", "label": "财务风险"}]' ;
    :outputVar "dimension" ;
    :stepDescription "选择审计维度" .

:AuditRiskStep rdf:type owl:NamedIndividual , :ReviewStep ;
    rdfs:label "审计风险检查" ;
    :stepOrder 3 ;
    :action "tool" ;
    :usesTool "information_extract" ;
    :hasParameter '{"text": "{{parsed_text}}", "dimension": "{{dimension}}"}' ;
    :outputVar "audit_result" ;
    :stepDescription "调用审计风险检查工具" .
"""

INVALID_TTL = "this is not a valid turtle file\n:foo :bar :baz .\n"


class FakeAIMessage:
    def __init__(self, content: str):
        self.content = content


class FakeModel:
    def __init__(self, content: str):
        self._content = content

    async def ainvoke(self, messages, **kwargs):
        return FakeAIMessage(self._content)


async def _create_test_db():
    engine = create_async_engine("sqlite+aiosqlite:///:memory:")
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    return async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)


async def _seed_user(db):
    user = User(username="test", hashed_password="x", role="admin", is_active=True)
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return user


@pytest.mark.asyncio
async def test_generate_ontology_success():
    session_maker = await _create_test_db()
    with tempfile.TemporaryDirectory() as tmp_dir:
        import src.ontology.generator as generator_module

        original_dir = generator_module.ONTOLOGY_DIR
        generator_module.ONTOLOGY_DIR = tmp_dir
        try:
            async with session_maker() as db:
                user = await _seed_user(db)
                model = FakeModel(VALID_TTL)
                result = await generate_ontology_from_description(
                    db=db,
                    name="财务审计",
                    namespace="http://sola.local/ontology/finance-audit",
                    description="财务审计业务本体",
                    instruction="设计一个财务审计流程：先解析报告，再选择维度，最后审计风险",
                    user_id=user.id,
                    model=model,
                )

            assert result["success"] is True
            ontology = result["ontology"]
            assert ontology.name == "财务审计"
            assert ontology.namespace == "http://sola.local/ontology/finance-audit"
            assert ontology.status == "active"
            assert ontology.is_system is False
            assert os.path.exists(ontology.file_path)
            assert ontology.file_path.startswith(tmp_dir)

            # 校验文件内容可加载
            from src.ontology.engine import OntologyEngine

            engine = OntologyEngine(ontology.file_path, ontology.namespace)
            steps = engine.get_process_steps("http://sola.local/ontology/finance-audit#FinanceAuditFlow")
            assert len(steps) == 3

            # 校验变更审计记录
            async with session_maker() as db:
                changes = (
                    await db.execute(
                        select(OntologyChange).where(OntologyChange.ontology_id == ontology.id)
                    )
                ).scalars().all()
                assert len(changes) == 1
                assert changes[0].change_type == "create"
                assert changes[0].applied_by == user.id
        finally:
            generator_module.ONTOLOGY_DIR = original_dir


@pytest.mark.asyncio
async def test_generate_ontology_invalid_ttl():
    session_maker = await _create_test_db()
    with tempfile.TemporaryDirectory() as tmp_dir:
        import src.ontology.generator as generator_module

        original_dir = generator_module.ONTOLOGY_DIR
        generator_module.ONTOLOGY_DIR = tmp_dir
        try:
            async with session_maker() as db:
                user = await _seed_user(db)
                model = FakeModel(INVALID_TTL)
                result = await generate_ontology_from_description(
                    db=db,
                    name="无效本体",
                    namespace="http://sola.local/ontology/invalid",
                    description="",
                    instruction="生成一个无效本体",
                    user_id=user.id,
                    model=model,
                )

            assert result["success"] is False
            assert "校验失败" in result["error"] or "解析" in result["error"]

            async with session_maker() as db:
                existing = (
                    await db.execute(
                        select(Ontology).where(Ontology.namespace == "http://sola.local/ontology/invalid")
                    )
                ).scalar_one_or_none()
                assert existing is None

            # 临时文件应被清理
            assert not any(f.endswith(".ttl") for f in os.listdir(tmp_dir))
        finally:
            generator_module.ONTOLOGY_DIR = original_dir


@pytest.mark.asyncio
async def test_generate_ontology_duplicate_namespace():
    session_maker = await _create_test_db()
    with tempfile.TemporaryDirectory() as tmp_dir:
        import src.ontology.generator as generator_module

        original_dir = generator_module.ONTOLOGY_DIR
        generator_module.ONTOLOGY_DIR = tmp_dir
        try:
            async with session_maker() as db:
                user = await _seed_user(db)
                existing = Ontology(
                    name="已有本体",
                    namespace="http://sola.local/ontology/existing",
                    version="1.0.0",
                    file_path=os.path.join(tmp_dir, "existing.ttl"),
                    status="active",
                    is_system=False,
                    created_by=user.id,
                )
                db.add(existing)
                await db.commit()

                model = FakeModel(VALID_TTL)
                result = await generate_ontology_from_description(
                    db=db,
                    name="新本体",
                    namespace="http://sola.local/ontology/existing",
                    description="",
                    instruction="设计流程",
                    user_id=user.id,
                    model=model,
                )

            assert result["success"] is False
            assert "命名空间已存在" in result["error"]
        finally:
            generator_module.ONTOLOGY_DIR = original_dir


if __name__ == "__main__":
    asyncio.run(test_generate_ontology_success())
