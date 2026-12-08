import logging
import os
from datetime import datetime
from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.deps import get_db
from src.auth.dependencies import get_current_active_user
from src.db.models import Document, User

logger = logging.getLogger(__name__)

router = APIRouter()


@router.get("/{doc_id}/download")
async def download_document(doc_id: str, db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_active_user)):
    """下载文档原始文件（Agent 附件链路依赖）。"""
    result = await db.execute(select(Document).where(Document.id == doc_id, Document.user_id == current_user.id))
    doc = result.scalar_one_or_none()
    if not doc:
        return {"success": False, "error": {"message": "Document not found"}, "timestamp": datetime.utcnow().isoformat()}

    if not os.path.exists(doc.file_path):
        return {"success": False, "error": {"message": "File not found on disk"}, "timestamp": datetime.utcnow().isoformat()}

    return FileResponse(doc.file_path, filename=doc.filename, media_type=doc.mime_type or "application/octet-stream")


@router.get("/{doc_id}/preview")
async def preview_document(doc_id: str, db: AsyncSession = Depends(get_db), current_user: User = Depends(get_current_active_user)):
    """在线预览文档原始文件（返回 inline Disposition，供 iframe/img 使用）。"""
    result = await db.execute(select(Document).where(Document.id == doc_id, Document.user_id == current_user.id))
    doc = result.scalar_one_or_none()
    if not doc:
        return {"success": False, "error": {"message": "Document not found"}, "timestamp": datetime.utcnow().isoformat()}

    if not os.path.exists(doc.file_path):
        return {"success": False, "error": {"message": "File not found on disk"}, "timestamp": datetime.utcnow().isoformat()}

    return FileResponse(
        doc.file_path,
        filename=doc.filename,
        media_type=doc.mime_type or "application/octet-stream",
        content_disposition_type="inline",
    )
