"""本体维护智能体：用自然语言修改本体。"""

import asyncio
import json
import logging
import os
import shutil
from datetime import datetime
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.models import Ontology, OntologyChange
from src.ontology.engine import OntologyEngine, OntologyEngineCache
from src.ontology.metrics import get_metrics
from src.ontology.patch import apply_patch, compute_diff
from src.ontology.concurrency import get_ontology_lock
from src.ontology.retry import async_retry

logger = logging.getLogger(__name__)

async def get_ontology_summary(file_path: str, namespace: str) -> dict[str, Any]:
    """生成本体摘要，供 LLM 理解当前结构。"""
    engine = OntologyEngine(file_path, namespace)
    onto = engine._onto
    classes = [c.name for c in onto.classes()]
    data_props = [p.name for p in onto.data_properties()]
    object_props = [p.name for p in onto.object_properties()]
    individuals = [i.name for i in onto.individuals()]
    return {
        "namespace": namespace,
        "classes": classes,
        "data_properties": data_props,
        "object_properties": object_props,
        "individuals": individuals,
    }


SYSTEM_PROMPT = """你是一名本体维护助手。用户会用自然语言描述对本体的修改需求。
请根据本体摘要，生成一段 JSON 格式的补丁操作列表。

支持的操作类型：
- add_class: 添加类
  {"op": "add_class", "name": "ServiceContract", "parent": "Contract", "label": "服务合同"}
- add_data_property: 添加数据属性
  {"op": "add_data_property", "name": "serviceTerm", "domain": "ServiceContract", "range": "string", "label": "服务期限"}
- add_object_property: 添加对象属性
  {"op": "add_object_property", "name": "belongsToProject", "domain": "Contract", "range": "Project"}
- add_step: 向流程添加步骤
  {"op": "add_step", "process": "ContractReviewFlow", "name": "CheckAmountStep", "order": 2, "action": "tool", "tool": "information_extract", "parameters": {"file_path": "{{file_path}}"}, "output_var": "amount", "description": "提取金额"}
  如果是 user_input 步骤：
  {"op": "add_step", "process": "ContractReviewFlow", "name": "SelectDimensionStep", "order": 2, "action": "user_input", "form_type": "select", "options": [{"value": "全部", "label": "全部"}], "output_var": "dimension", "description": "选择维度"}
- update_individual_data: 更新某个 individual 的数据属性值
  {"op": "update_individual_data", "individual": "ParseContractStep", "property": "hasParameter", "value": {"file_path": "{{file_path}}"}}

要求：
1. 只输出合法的 JSON 数组，不要包含任何解释性文字。
2. 引用的类/属性名必须来自本体摘要，不存在则先 add_class/add_data_property/add_object_property。
3. 新增步骤的 order 应保证不重复，必要时重新排列已有步骤的 order。
4. 属性值若是字符串直接写；若是对象或数组，直接用 JSON 对象/数组。
"""


@async_retry(max_attempts=2, delay=0.5, backoff=2.0, exceptions=(Exception,))
async def parse_instruction_with_llm(
    instruction: str,
    ontology_summary: dict[str, Any],
    model: Any,
) -> list[dict]:
    """调用 LLM 将自然语言指令解析为补丁列表。"""
    from langchain_core.messages import SystemMessage, HumanMessage

    user_content = f"""本体摘要：
{json.dumps(ontology_summary, ensure_ascii=False, indent=2)}

用户指令：{instruction}

请直接输出 JSON 补丁数组："""

    messages = [SystemMessage(content=SYSTEM_PROMPT), HumanMessage(content=user_content)]
    response = await model.ainvoke(messages)
    content = response.content if isinstance(response.content, str) else str(response.content)

    if "```" in content:
        parts = content.split("```")
        if len(parts) >= 2:
            content = parts[1]
            if content.startswith("json"):
                content = content[4:]

    try:
        return json.loads(content.strip())
    except json.JSONDecodeError as e:
        raise ValueError(f"LLM 返回的补丁 JSON 解析失败: {e}\n内容: {content}") from e


async def propose_changes(
    db: AsyncSession,
    ontology: Ontology,
    instruction: str,
    user_id: Optional[str],
    model: Any,
) -> dict[str, Any]:
    """根据自然语言指令生成变更提案（包含 diff）。"""
    summary = await get_ontology_summary(ontology.file_path, ontology.namespace)
    operations = await parse_instruction_with_llm(instruction, summary, model)

    timestamp = datetime.utcnow().strftime("%Y%m%d%H%M%S")
    candidate_path = ontology.file_path.replace(".ttl", f"-candidate-{timestamp}.ttl")

    patch_result = apply_patch(ontology.file_path, candidate_path, operations, ontology.namespace)
    if not patch_result["success"]:
        return {"success": False, "error": patch_result["error"]}

    diff = compute_diff(ontology.file_path, candidate_path)

    try:
        OntologyEngine(candidate_path, ontology.namespace)
    except Exception as e:
        return {"success": False, "error": f"补丁后本体无法通过一致性加载: {e}"}

    change = OntologyChange(
        ontology_id=ontology.id,
        change_type="update",
        change_detail={
            "instruction": instruction,
            "operations": operations,
            "candidate_path": candidate_path,
            "diff": diff,
            "affected": patch_result["affected"],
        },
        applied_by=user_id,
    )
    db.add(change)
    await db.commit()
    await db.refresh(change)

    get_metrics().inc("maintenance_proposed")
    logger.info(
        f"Ontology change proposed ontology={ontology.id} change={change.id} "
        f"ops={len(operations)} added={diff['added_count']} removed={diff['removed_count']}"
    )

    return {
        "success": True,
        "change_id": change.id,
        "operations": operations,
        "affected": patch_result["affected"],
        "diff": diff,
        "candidate_path": candidate_path,
    }


async def apply_changes(
    db: AsyncSession,
    ontology: Ontology,
    change_id: str,
    user_id: Optional[str],
) -> dict[str, Any]:
    """应用已确认的变更提案。"""
    async with get_ontology_lock(ontology.id):
        result = await db.execute(
            select(OntologyChange).where(
                OntologyChange.id == change_id,
                OntologyChange.ontology_id == ontology.id,
            )
        )
        change = result.scalar_one_or_none()
        if not change:
            return {"success": False, "error": "变更记录不存在"}

        detail = change.change_detail or {}
        candidate_path = detail.get("candidate_path")
        if not candidate_path or not os.path.exists(candidate_path):
            return {"success": False, "error": "候选本体文件不存在，无法应用"}

        backup_path = ontology.file_path.replace(".ttl", f"-backup-{datetime.utcnow().strftime('%Y%m%d%H%M%S')}.ttl")
        try:
            shutil.copy2(ontology.file_path, backup_path)
        except Exception as e:
            return {"success": False, "error": f"备份当前本体失败: {e}"}

        try:
            shutil.copy2(candidate_path, ontology.file_path)
        except Exception as e:
            return {"success": False, "error": f"应用候选本体失败: {e}"}

        version_parts = ontology.version.split(".")
        try:
            version_parts[-1] = str(int(version_parts[-1]) + 1)
        except ValueError:
            version_parts = ["1", "0", "1"]
        ontology.version = ".".join(version_parts)
        ontology.updated_at = datetime.utcnow()

        OntologyEngineCache.invalidate(ontology.file_path, ontology.namespace)

        change.applied_at = datetime.utcnow()
        change.change_detail["applied_at"] = change.applied_at.isoformat()
        change.change_detail["backup_path"] = backup_path

        await db.commit()
        await db.refresh(ontology)

        get_metrics().inc("maintenance_applied")
        logger.info(
            f"Ontology change applied ontology={ontology.id} change={change_id} "
            f"version={ontology.version} backup={backup_path}"
        )

        return {"success": True, "ontology_id": ontology.id, "version": ontology.version}


async def revert_changes(
    db: AsyncSession,
    ontology: Ontology,
    change_id: str,
) -> dict[str, Any]:
    """根据备份回退变更。"""
    async with get_ontology_lock(ontology.id):
        result = await db.execute(
            select(OntologyChange).where(
                OntologyChange.id == change_id,
                OntologyChange.ontology_id == ontology.id,
            )
        )
        change = result.scalar_one_or_none()
        if not change:
            return {"success": False, "error": "变更记录不存在"}

        detail = change.change_detail or {}
        backup_path = detail.get("backup_path")
        if not backup_path or not os.path.exists(backup_path):
            return {"success": False, "error": "备份文件不存在，无法回退"}

        shutil.copy2(backup_path, ontology.file_path)

        OntologyEngineCache.invalidate(ontology.file_path, ontology.namespace)

        new_change = OntologyChange(
            ontology_id=ontology.id,
            change_type="revert",
            change_detail={"reverted_from": change_id},
            reverted_from=change_id,
        )
        db.add(new_change)
        await db.commit()

        get_metrics().inc("maintenance_reverted")
        logger.info(f"Ontology change reverted ontology={ontology.id} change={change_id}")

        return {"success": True, "ontology_id": ontology.id}
