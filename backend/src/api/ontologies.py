"""本体管理 API（含本体维护智能体）。"""

import os
from datetime import datetime
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.config import settings
from src.deps import get_db
from src.auth.dependencies import get_current_active_user, require_admin
from src.db.models import User, Ontology, OntologyChange
from src.models.router import ModelRouter
from src.ontology import OntologyEngineCache
from src.ontology.generator import generate_ontology_from_description
from src.ontology.maintenance import propose_changes, apply_changes, revert_changes
from src.ontology.metrics import get_metrics

router = APIRouter()


class CreateOntologyRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=100, description="本体名称")
    namespace: Optional[str] = Field(None, max_length=255, description="命名空间 IRI，留空则自动生成")
    description: Optional[str] = Field(None, description="业务描述")
    instruction: str = Field(..., min_length=1, description="自然语言流程要求")
    tool_ids: Optional[list] = Field(None, description="指定优先复用的工具 tool_id 列表")


@router.post("/ontologies")
async def create_ontology(
    request: CreateOntologyRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """根据自然语言描述生成并保存新的业务本体（仅管理员）。"""
    router = ModelRouter(db)
    try:
        model = await router.get_chat_model("ontology_generation")
    except Exception:
        try:
            model = await router.get_chat_model("chat")
        except Exception as e:
            raise HTTPException(status_code=503, detail=f"无法获取生成模型: {e}")

    result = await generate_ontology_from_description(
        db=db,
        name=request.name,
        namespace=request.namespace,
        description=request.description,
        instruction=request.instruction,
        user_id=current_user.id,
        model=model,
        tool_ids=request.tool_ids,
    )
    if not result["success"]:
        raise HTTPException(status_code=400, detail=result["error"])

    ontology = result["ontology"]
    return {
        "success": True,
        "data": {
            "id": ontology.id,
            "name": ontology.name,
            "namespace": ontology.namespace,
            "version": ontology.version,
            "status": ontology.status,
            "is_system": ontology.is_system,
            "description": ontology.description,
            "file_path": ontology.file_path,
            "created_at": ontology.created_at.isoformat() if ontology.created_at else None,
        },
        "timestamp": datetime.utcnow().isoformat(),
    }


@router.get("/ontologies")
async def list_ontologies(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """列出所有本体（仅管理员）。"""
    result = await db.execute(select(Ontology).order_by(Ontology.created_at.desc()))
    rows = result.scalars().all()
    return {
        "success": True,
        "data": [
            {
                "id": r.id,
                "name": r.name,
                "namespace": r.namespace,
                "version": r.version,
                "status": r.status,
                "is_system": r.is_system,
                "description": r.description,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            }
            for r in rows
        ],
        "timestamp": __import__("datetime").datetime.utcnow().isoformat(),
    }


@router.get("/ontologies/{ontology_id}/steps")
async def get_ontology_steps(
    ontology_id: str,
    process_iri: Optional[str] = None,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """获取指定本体的流程步骤。"""
    result = await db.execute(select(Ontology).where(Ontology.id == ontology_id))
    ontology = result.scalar_one_or_none()
    if not ontology:
        raise HTTPException(status_code=404, detail="本体不存在")

    engine = await OntologyEngineCache.aget(ontology.file_path, ontology.namespace)
    if not process_iri:
        process = engine.get_default_process_iri()
        if not process:
            process = f"{ontology.namespace}#ContractReviewFlow"
    else:
        process = process_iri
    steps = engine.get_process_steps(process)
    return {
        "success": True,
        "data": {"ontology_id": ontology_id, "process_iri": process, "steps": steps},
        "timestamp": __import__("datetime").datetime.utcnow().isoformat(),
    }


@router.post("/ontologies/{ontology_id}/propose")
async def propose_ontology_change(
    ontology_id: str,
    request: dict,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """根据自然语言指令生成本体变更提案。

    Body: {"instruction": "添加一个服务合同类型..."}
    """
    instruction = request.get("instruction")
    if not instruction:
        raise HTTPException(status_code=400, detail="缺少 instruction 字段")

    result = await db.execute(select(Ontology).where(Ontology.id == ontology_id))
    ontology = result.scalar_one_or_none()
    if not ontology:
        raise HTTPException(status_code=404, detail="本体不存在")
    if ontology.is_system:
        # 系统本体允许修改，但会通过副本+版本链保护
        pass

    router = ModelRouter(db)
    try:
        model = await router.get_chat_model("chat")
    except Exception as e:
        raise HTTPException(status_code=503, detail=f"无法获取对话模型: {e}")

    proposal = await propose_changes(db, ontology, instruction, current_user.id, model)
    if not proposal["success"]:
        raise HTTPException(status_code=400, detail=proposal.get("error"))

    return {
        "success": True,
        "data": proposal,
        "timestamp": __import__("datetime").datetime.utcnow().isoformat(),
    }


@router.post("/ontologies/{ontology_id}/apply")
async def apply_ontology_change(
    ontology_id: str,
    request: dict,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """应用已确认的变更提案。

    Body: {"change_id": "..."}
    """
    change_id = request.get("change_id")
    if not change_id:
        raise HTTPException(status_code=400, detail="缺少 change_id 字段")

    result = await db.execute(select(Ontology).where(Ontology.id == ontology_id))
    ontology = result.scalar_one_or_none()
    if not ontology:
        raise HTTPException(status_code=404, detail="本体不存在")

    apply_result = await apply_changes(db, ontology, change_id, current_user.id)
    if not apply_result["success"]:
        raise HTTPException(status_code=400, detail=apply_result.get("error"))

    # 使引擎缓存失效，下次重新加载
    OntologyEngineCache.invalidate(ontology.file_path, ontology.namespace)

    return {
        "success": True,
        "data": apply_result,
        "timestamp": __import__("datetime").datetime.utcnow().isoformat(),
    }


@router.post("/ontologies/{ontology_id}/revert")
async def revert_ontology_change(
    ontology_id: str,
    request: dict,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """回退到变更前的备份版本。

    Body: {"change_id": "..."}
    """
    change_id = request.get("change_id")
    if not change_id:
        raise HTTPException(status_code=400, detail="缺少 change_id 字段")

    result = await db.execute(select(Ontology).where(Ontology.id == ontology_id))
    ontology = result.scalar_one_or_none()
    if not ontology:
        raise HTTPException(status_code=404, detail="本体不存在")

    revert_result = await revert_changes(db, ontology, change_id)
    if not revert_result["success"]:
        raise HTTPException(status_code=400, detail=revert_result.get("error"))

    OntologyEngineCache.invalidate(ontology.file_path, ontology.namespace)

    return {
        "success": True,
        "data": revert_result,
        "timestamp": __import__("datetime").datetime.utcnow().isoformat(),
    }


@router.get("/ontology-metrics")
async def ontology_metrics(
    current_user: User = Depends(require_admin),
):
    """返回本体论模块的监控指标。"""
    return {
        "success": True,
        "data": get_metrics().to_dict(),
        "timestamp": __import__("datetime").datetime.utcnow().isoformat(),
    }


@router.get("/ontologies/{ontology_id}/changes/{change_id}/content")
async def get_change_content(
    ontology_id: str,
    change_id: str,
    side: str = "after",
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """返回某次变更的 before/after 本体文件内容，用于版本对比。

    side=before：返回变更前版本（已应用则取 backup，未应用则取当前文件）。
    side=after：返回变更后版本（已应用则取 candidate，否则取当前文件）。
    """
    result = await db.execute(select(Ontology).where(Ontology.id == ontology_id))
    ontology = result.scalar_one_or_none()
    if not ontology:
        raise HTTPException(status_code=404, detail="本体不存在")

    change_result = await db.execute(
        select(OntologyChange).where(
            OntologyChange.id == change_id,
            OntologyChange.ontology_id == ontology_id,
        )
    )
    change = change_result.scalar_one_or_none()
    if not change:
        raise HTTPException(status_code=404, detail="变更记录不存在")

    detail = change.change_detail or {}
    candidate_path = detail.get("candidate_path")
    backup_path = detail.get("backup_path")
    current_path = ontology.file_path

    if side == "before":
        file_path = backup_path or current_path
    elif side == "after":
        file_path = candidate_path or current_path
    else:
        raise HTTPException(status_code=400, detail="side 必须是 before 或 after")

    if not file_path or not os.path.isfile(file_path):
        raise HTTPException(status_code=404, detail=f"{side} 版本文件不存在")

    # 安全检查：文件必须位于 DATA_DIR 内
    data_dir = os.path.abspath(settings.data_dir)
    abs_path = os.path.abspath(file_path)
    if not (abs_path == data_dir or abs_path.startswith(data_dir + os.sep)):
        raise HTTPException(status_code=403, detail="文件路径不在允许范围内")

    try:
        with open(abs_path, "r", encoding="utf-8") as f:
            content = f.read()
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"读取文件失败: {e}")

    return {
        "success": True,
        "data": {
            "side": side,
            "file_path": file_path,
            "content": content,
        },
        "timestamp": datetime.utcnow().isoformat(),
    }


@router.get("/ontologies/{ontology_id}/changes")
async def list_ontology_changes(
    ontology_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """列出本体的变更历史。"""
    result = await db.execute(
        select(OntologyChange)
        .where(OntologyChange.ontology_id == ontology_id)
        .order_by(OntologyChange.applied_at.desc())
    )
    rows = result.scalars().all()
    return {
        "success": True,
        "data": [
            {
                "id": r.id,
                "change_type": r.change_type,
                "change_detail": r.change_detail,
                "applied_by": r.applied_by,
                "applied_at": r.applied_at.isoformat() if r.applied_at else None,
                "reverted_from": r.reverted_from,
            }
            for r in rows
        ],
        "timestamp": __import__("datetime").datetime.utcnow().isoformat(),
    }
