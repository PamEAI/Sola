"""workspace.py — 批处理工作区只读浏览端点（SOLA's Computer Tab4 数据源）。

只读访问 {DATA_DIR}/workspace/{job_id}/ 目录树与文件内容（realpath 防穿越），
供面板展示 batch_parse / archive_unpack 等批处理工具的中间产物。
工作区文件不建 Document 记录、不出现在任何列表（计划 v2.0 D3）。
"""

import logging
from pathlib import Path
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import FileResponse
from sqlalchemy.ext.asyncio import AsyncSession

from src.config import settings
from src.deps import get_db
from src.auth.dependencies import get_current_active_user
from src.db.models import User
from src.tools import _workspace as ws

logger = logging.getLogger(__name__)

router = APIRouter()

# 树递归深度与条目上限（防超大工作区拖垮面板）
_MAX_TREE_DEPTH = 5
_MAX_TREE_ENTRIES = 2000

_PREVIEW_EXTS = {".txt", ".md", ".json", ".csv", ".xml", ".html", ".log"}
_IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".svg", ".bmp"}


def _resolve_job_root(job_id: str) -> Path:
    """校验 job_id 并返回工作区根目录（防穿越）。"""
    if not ws.is_valid_job_id(job_id):
        raise HTTPException(status_code=400, detail=f"非法 job_id: {job_id}")
    root = ws.workspace_root(job_id)
    if not root.exists():
        raise HTTPException(status_code=404, detail=f"工作区不存在: {job_id}")
    return root


def _safe_child(root: Path, rel_path: str) -> Path:
    """拼接相对路径并做 realpath 防穿越校验。"""
    p = (root / rel_path).resolve()
    if p != root.resolve() and root.resolve() not in p.parents:
        raise HTTPException(status_code=400, detail="路径越界（拒绝访问）")
    if not p.exists():
        raise HTTPException(status_code=404, detail=f"文件不存在: {rel_path}")
    return p


@router.get("/{job_id}/tree")
async def workspace_tree(
    job_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """返回工作区目录树（递归，限制深度与条目数）。"""
    root = _resolve_job_root(job_id)

    def _build(dir_path: Path, depth: int, counter: list[int]) -> Optional[dict]:
        if depth > _MAX_TREE_DEPTH or counter[0] >= _MAX_TREE_ENTRIES:
            return None
        node = {"name": dir_path.name, "path": str(dir_path.relative_to(root)), "type": "dir", "children": []}
        try:
            entries = sorted(dir_path.iterdir(), key=lambda e: (not e.is_dir(), e.name.lower()))
        except OSError:
            return node
        for entry in entries:
            if counter[0] >= _MAX_TREE_ENTRIES:
                break
            rel = str(entry.relative_to(root))
            if entry.is_dir():
                child = _build(entry, depth + 1, counter)
                if child:
                    node["children"].append(child)
                    counter[0] += 1
            elif entry.is_file():
                suffix = entry.suffix.lower()
                node["children"].append({
                    "name": entry.name,
                    "path": rel,
                    "type": "file",
                    "size": entry.stat().st_size,
                    "mime": "image" if suffix in _IMAGE_EXTS else ("text" if suffix in _PREVIEW_EXTS else "file"),
                })
                counter[0] += 1
        return node

    tree = _build(root, 0, [0]) or {"name": root.name, "path": "", "type": "dir", "children": []}
    # manifest 信息（供面板显示统计）
    manifest = {}
    try:
        manifest = ws.load_manifest(job_id)
    except Exception:
        pass
    return {
        "success": True,
        "data": {
            "job_id": job_id,
            "tree": tree,
            "stats": manifest.get("stats", {}),
            "history": manifest.get("history", []),
        },
        "timestamp": "",
    }


@router.get("/{job_id}/file")
async def workspace_file(
    job_id: str,
    path: str = Query(...),
    preview: bool = Query(False),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """读取工作区文件内容（preview=true 返回文本/图片 base64，供面板预览）。"""
    from datetime import datetime

    root = _resolve_job_root(job_id)
    target = _safe_child(root, path)
    if target.is_dir():
        raise HTTPException(status_code=400, detail="目标是目录")

    suffix = target.suffix.lower()
    if preview and suffix in _PREVIEW_EXTS:
        try:
            content = target.read_text(encoding="utf-8", errors="replace")[:20000]
        except Exception:
            content = ""
        return {"success": True, "data": {"path": path, "type": "text", "content": content}, "timestamp": datetime.utcnow().isoformat()}

    if preview and suffix in _IMAGE_EXTS:
        import base64
        data = base64.b64encode(target.read_bytes()).decode()
        mime = {"png": "image/png", "jpg": "image/jpeg", "jpeg": "image/jpeg", "gif": "image/gif",
                "webp": "image/webp", "svg": "image/svg+xml", "bmp": "image/bmp"}.get(suffix.lstrip("."), "application/octet-stream")
        return {"success": True, "data": {"path": path, "type": "image", "mime": mime, "content": data}, "timestamp": datetime.utcnow().isoformat()}

    return FileResponse(target, filename=target.name)
