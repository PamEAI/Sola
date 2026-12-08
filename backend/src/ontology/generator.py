"""本体生成器：用自然语言描述生成新的业务本体（TTL）。"""

import asyncio
import logging
import os
import re
import shutil
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.config import settings
from src.db.models import Ontology, OntologyChange
from src.ontology.engine import OntologyEngine
from src.ontology.metrics import get_metrics
from src.ontology.retry import async_retry
from src.ontology.storage import ONTOLOGY_DIR

logger = logging.getLogger(__name__)


SYSTEM_PROMPT = """你是一名 SoLa 业务本体设计专家。请根据用户提供的业务场景描述，生成一个完整、合法的 Turtle（TTL）格式 OWL 本体文件。

输出要求：
1. 只输出 Turtle 代码，不要任何解释性文字、Markdown 代码块标记或额外注释。
2. 必须包含以下前缀声明：
   @prefix : <{namespace}#> .
   @prefix owl: <http://www.w3.org/2002/07/owl#> .
   @prefix rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .
   @prefix xml: <http://www.w3.org/XML/1998/namespace> .
   @prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
   @prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .
3. 必须声明一个 owl:Ontology 头：
   <{namespace}> rdf:type owl:Ontology ; rdfs:label "{label}" ; owl:versionInfo "1.0.0" .
4. 必须声明类 :ReviewProcess 和 :ReviewStep。
5. 必须声明至少一个 :ReviewProcess 的 NamedIndividual，并用 :hasStep 关联若干 :ReviewStep 的 NamedIndividual。
6. 每个 ReviewStep 必须包含：
   - :stepOrder （整数，从 1 开始递增）
   - :action （"tool" 或 "user_input"）
   - :stepDescription （步骤描述）
   - :outputVar （输出变量名）
   当 action="tool" 时，还需 :usesTool （工具名）和 :hasParameter （JSON 参数字符串，可包含 {{变量名}} 占位符）。
   当 action="user_input" 时，还需 :formType （如 "select"/"text"/"radio"）和 :options （JSON 数组字符串，仅 select/radio 需要）。
7. 可以根据业务需要添加自定义类、属性或数据属性。

最小示例：
```ttl
@prefix : <http://sola.local/ontology/example#> .
@prefix owl: <http://www.w3.org/2002/07/owl#> .
@prefix rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#> .
@prefix xml: <http://www.w3.org/XML/1998/namespace> .
@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
@prefix rdfs: <http://www.w3.org/2000/01/rdf-schema#> .

<http://sola.local/ontology/example> rdf:type owl:Ontology ;
    rdfs:label "示例审查" ;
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

:ExampleFlow rdf:type owl:NamedIndividual , :ReviewProcess ;
    rdfs:label "示例流程" ;
    :hasStep :ParseStep , :ConfirmStep .

:ParseStep rdf:type owl:NamedIndividual , :ReviewStep ;
    rdfs:label "解析文档" ;
    :stepOrder 1 ;
    :action "tool" ;
    :usesTool "document_parse" ;
    :hasParameter '{{"file_path": "{{file_path}}"}}' ;
    :outputVar "parsed_text" ;
    :stepDescription "解析上传的文档" .

:ConfirmStep rdf:type owl:NamedIndividual , :ReviewStep ;
    rdfs:label "确认维度" ;
    :stepOrder 2 ;
    :action "user_input" ;
    :formType "select" ;
    :options '[{{"value": "全部", "label": "全部"}}]' ;
    :outputVar "dimension" ;
    :stepDescription "选择审查维度" .
```

请严格按上述格式生成本体，namespace 必须为 {namespace}，本体标签为 {label}。
"""


def _safe_slug(name: str) -> str:
    """将名称转换为可用作文件名和 URL 路径的安全 slug。"""
    slug = re.sub(r"[^a-zA-Z0-9_-]+", "-", name).strip("-").lower()
    if not slug:
        from src.db.models import generate_uuid
        slug = f"generated-{generate_uuid()[:8]}"
    return slug[:80]


def _strip_code_fences(content: str) -> str:
    """去除 LLM 可能包裹的 Markdown 代码块。"""
    content = content.strip()
    if content.startswith("```"):
        lines = content.splitlines()
        # 去掉第一行 ```ttl / ```
        if lines[0].startswith("```"):
            lines = lines[1:]
        # 去掉最后一行 ```
        if lines and lines[-1].strip() == "```":
            lines = lines[:-1]
        content = "\n".join(lines)
    return content.strip()


async def _load_reuse_tools(
    db: AsyncSession,
    tool_ids: Optional[list],
) -> tuple[list, list]:
    """加载可复用工具：全部 general 作用域工具 + 用户指定的优先复用工具。"""
    from src.db.models import AgentTool

    result = await db.execute(
        select(AgentTool).where(AgentTool.status == "active", AgentTool.scope == "general")
    )
    general = list(result.scalars().all())
    selected: list = []
    if tool_ids:
        result_sel = await db.execute(
            select(AgentTool).where(AgentTool.tool_id.in_(tool_ids), AgentTool.status == "active")
        )
        selected = list(result_sel.scalars().all())
    return general, selected


def _build_tools_context(general: list, selected: list) -> str:
    """组装可复用工具提示，引导 LLM 复用已注册工具而非编造工具名。"""
    import json as _json

    sections = []
    if selected:
        lines = ["用户指定必须优先复用的已注册工具（:usesTool 必须使用这些工具名，:hasParameter 的参数名参照其参数 Schema）："]
        for t in selected:
            schema = _json.dumps(t.parameters or {}, ensure_ascii=False)
            lines.append(f"### {t.tool_id}（{t.name}）\n描述：{t.description}\n参数 Schema：{schema}")
        sections.append("\n\n".join(lines))
    if general:
        names = "、".join(f"{t.tool_id}（{t.name}）" for t in general)
        sections.append(f"其他可复用的已注册通用工具：{names}")
    sections.append(
        "规则：tool 步骤的 :usesTool 优先使用上述已注册工具名；确无合适工具时才允许使用语义化占位工具名（执行前需管理员另行创建同名工具）。"
    )
    return "\n\n".join(sections)


@async_retry(max_attempts=2, delay=0.5, backoff=2.0, exceptions=(Exception,))
async def generate_ttl_with_llm(
    namespace: str,
    label: str,
    description: str,
    instruction: str,
    model: Any,
    tools_context: str = "",
) -> str:
    """调用 LLM 生成 TTL 字符串。"""
    from langchain_core.messages import SystemMessage, HumanMessage

    system = SYSTEM_PROMPT.format(namespace=namespace, label=label)
    user_content = f"""业务描述：{description or '无'}

具体要求：{instruction}

{tools_context}

请直接输出 Turtle 本体代码："""

    messages = [SystemMessage(content=system), HumanMessage(content=user_content)]
    response = await model.ainvoke(messages, max_tokens=4096)
    content = response.content if isinstance(response.content, str) else str(response.content)
    return _strip_code_fences(content)


def _validate_ttl_file(file_path: str, namespace: str) -> None:
    """校验 TTL 文件能被 OntologyEngine 加载且至少包含一个 ReviewProcess。"""
    engine = OntologyEngine(file_path, namespace)
    process = engine.get_default_process_iri()
    if not process:
        raise ValueError("生成的本体中未找到 ReviewProcess 流程个体")
    steps = engine.get_process_steps(process)
    if not steps:
        raise ValueError("生成的 ReviewProcess 未包含任何 ReviewStep 步骤")


def _ensure_ontology_dir() -> None:
    os.makedirs(ONTOLOGY_DIR, exist_ok=True)


async def generate_ontology_from_description(
    db: AsyncSession,
    name: str,
    namespace: Optional[str],
    description: Optional[str],
    instruction: str,
    user_id: Optional[str],
    model: Any,
    tool_ids: Optional[list] = None,
) -> dict[str, Any]:
    """根据自然语言描述生成并持久化一个新的业务本体。

    Returns:
        {"success": True, "ontology": Ontology} 或 {"success": False, "error": str}
    """
    _ensure_ontology_dir()

    slug = _safe_slug(name)
    final_namespace = namespace or f"http://sola.local/ontology/{slug}"

    # 唯一性检查
    existing_ns = await db.execute(select(Ontology).where(Ontology.namespace == final_namespace))
    if existing_ns.scalar_one_or_none():
        return {"success": False, "error": f"命名空间已存在: {final_namespace}"}

    existing_name = await db.execute(select(Ontology).where(Ontology.name == name))
    if existing_name.scalar_one_or_none():
        return {"success": False, "error": f"本体名称已存在: {name}"}

    target_path = os.path.join(ONTOLOGY_DIR, f"{slug}.ttl")
    if os.path.exists(target_path):
        return {"success": False, "error": f"目标文件已存在: {target_path}"}

    try:
        general_tools, selected_tools = await _load_reuse_tools(db, tool_ids)
        tools_context = _build_tools_context(general_tools, selected_tools)
        ttl_content = await generate_ttl_with_llm(
            namespace=final_namespace,
            label=name,
            description=description or "",
            instruction=instruction,
            model=model,
            tools_context=tools_context,
        )
    except Exception as e:
        logger.warning(f"LLM 生成本体失败: {e}")
        return {"success": False, "error": f"LLM 生成本体失败: {e}"}

    # 写入临时文件并校验（必须保留 .ttl 后缀，OntologyEngine 据此判断格式）
    timestamp = datetime.utcnow().strftime("%Y%m%d%H%M%S")
    temp_path = os.path.join(ONTOLOGY_DIR, f"{slug}-tmp-{timestamp}.ttl")
    try:
        with open(temp_path, "w", encoding="utf-8") as f:
            f.write(ttl_content)

        await asyncio.to_thread(_validate_ttl_file, temp_path, final_namespace)

        shutil.move(temp_path, target_path)
    except Exception as e:
        if os.path.exists(temp_path):
            try:
                with open(temp_path, "r", encoding="utf-8") as debug_f:
                    debug_content = debug_f.read()
            except Exception:
                debug_content = "<无法读取临时文件>"
            os.remove(temp_path)
        else:
            debug_content = "<临时文件未生成>"
        logger.warning(f"生成本体校验失败: {e}\n生成的 TTL 内容（前 1000 字符）:\n{debug_content[:1000]}")
        return {"success": False, "error": f"生成本体校验失败: {e}"}

    # 写入数据库
    ontology = Ontology(
        name=name,
        namespace=final_namespace,
        version="1.0.0",
        file_path=target_path,
        description=description or "",
        status="active",
        is_system=False,
        created_by=user_id,
    )
    db.add(ontology)
    await db.flush()

    change = OntologyChange(
        ontology_id=ontology.id,
        change_type="create",
        change_detail={
            "instruction": instruction,
            "description": description,
            "namespace": final_namespace,
            "file_path": target_path,
            "raw_ttl": ttl_content,
        },
        applied_by=user_id,
        applied_at=datetime.utcnow(),
    )
    db.add(change)
    await db.commit()
    await db.refresh(ontology)

    get_metrics().inc("maintenance_proposed")
    get_metrics().inc("maintenance_applied")
    logger.info(f"Ontology generated name={name} namespace={final_namespace} path={target_path}")

    return {"success": True, "ontology": ontology}
