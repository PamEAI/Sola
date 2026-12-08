"""_workspace.py — 批处理工具的工作区与 manifest 管理。

批处理类工具（archive_unpack / file_sort_rename / batch_parse / batch_extract /
pipeline_finalize）共享的中间产物载体：

    {DATA_DIR}/workspace/{job_id}/
    ├── inbox/          # archive_unpack 解包落点（保留原始目录结构）
    ├── sorted/         # file_sort_rename 归类输出（按类别建子目录）
    ├── results/        # batch_parse / batch_extract 逐文件结果（.md / .json）
    └── manifest.json   # 唯一事实源：清单 + 状态 + 历史

约定（与 docs 计划 v2.0 §3 一致）：
- workspace 目录**不进** _extract_generated_files 白名单（中间区），
  最终交付物一律经 export_file() 进 exports_dir（交付区）后以「生成文件」下载卡片返回。
- job_id 必须是 UUID 格式（varchar(36) 约束，同时防止路径穿越）。
"""

import json
import re
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from src.config import settings

# 文件状态枚举（manifest.files[].status）
STATUS_UNPACKED = "unpacked"
STATUS_SORTED = "sorted"
STATUS_PARSED = "parsed"
STATUS_EXTRACTED = "extracted"
STATUS_FAILED = "failed"
STATUS_SKIPPED = "skipped"

# 动作枚举（manifest.history[].action）
ACTION_UNPACK = "unpack"
ACTION_SORT = "sort"
ACTION_PARSE = "parse"
ACTION_EXTRACT = "extract"
ACTION_RETRY = "retry"

_UUID_RE = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")


def is_valid_job_id(job_id: str) -> bool:
    """job_id 必须为 UUID 格式（防路径穿越 + 数据库 varchar(36) 兼容）。"""
    return bool(_UUID_RE.match(job_id or ""))


def new_job_id() -> str:
    return str(uuid.uuid4())


def workspace_root(job_id: str) -> Path:
    """返回 job_id 对应的工作区根目录（不创建）。非法 job_id 直接拒绝。"""
    if not is_valid_job_id(job_id):
        raise ValueError(f"非法 job_id: {job_id!r}（必须为 UUID）")
    return Path(settings.workspace_dir) / job_id


def resolve_file_path(root: Path, entry: dict[str, Any]) -> Path:
    """解析文件物理路径：优先 rel_path；不存在时回退 sorted_path。

    兼容旧版本 file_sort_rename 产生的 manifest（移动文件后只写 sorted_path、
    未同步 rel_path 的 bug），使已失败 job 可直接 retry 恢复。
    两者都不存在时返回 rel_path 拼接结果（由调用方统一报「文件不存在」）。
    """
    rel = entry.get("rel_path")
    p = root / rel if rel else None
    if p is not None and p.exists():
        return p
    alt = entry.get("sorted_path")
    if alt:
        q = root / alt
        if q.exists():
            return q
    return p if p is not None else root / (rel or alt or "")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def make_file_entry(rel_path: str, size: int) -> dict[str, Any]:
    """构造 manifest.files 中的单文件条目。"""
    ext = Path(rel_path).suffix.lower()
    return {
        "id": f"f{abs(hash(rel_path)):08x}",
        "rel_path": rel_path,
        "ext": ext,
        "size": size,
        "category": None,
        "new_name": None,
        "sorted_path": None,
        "status": STATUS_UNPACKED,
        "error": None,
        "attempts": 0,
        "model_used": None,
        "result_path": None,
    }


def create_workspace(job_id: Optional[str] = None, source: Optional[dict] = None) -> dict[str, Any]:
    """创建新工作区并初始化 manifest。返回 manifest 结构。"""
    job_id = job_id or new_job_id()
    if not is_valid_job_id(job_id):
        raise ValueError(f"非法 job_id: {job_id!r}")
    root = workspace_root(job_id)
    for sub in ("inbox", "sorted", "results"):
        (root / sub).mkdir(parents=True, exist_ok=True)
    manifest: dict[str, Any] = {
        "job_id": job_id,
        "created_at": _now(),
        "source": source or {"type": "unknown", "ref": None},
        "files": [],
        "stats": {"total": 0, "by_ext": {}, "by_category": {}, "parsed": 0, "extracted": 0, "failed": 0},
        "history": [],
    }
    save_manifest(job_id, manifest)
    return manifest


def load_manifest(job_id: str) -> dict[str, Any]:
    """加载 manifest；不存在时抛 FileNotFoundError。"""
    path = workspace_root(job_id) / "manifest.json"
    if not path.exists():
        raise FileNotFoundError(f"manifest 不存在: {path}")
    return json.loads(path.read_text(encoding="utf-8"))


def save_manifest(job_id: str, manifest: dict[str, Any]) -> None:
    """原子写入 manifest。"""
    path = workspace_root(job_id) / "manifest.json"
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)


def update_file_status(job_id: str, file_id: str, **fields: Any) -> dict[str, Any]:
    """更新单个文件条目的字段并重算 stats。返回更新后的 manifest。"""
    manifest = load_manifest(job_id)
    for entry in manifest["files"]:
        if entry["id"] == file_id:
            entry.update(fields)
            # 失败/重试次数自增由调用方显式传入
            _recalc_stats(manifest)
            save_manifest(job_id, manifest)
            return manifest
    raise KeyError(f"file_id 不存在: {file_id}")


def add_files(job_id: str, entries: list[dict[str, Any]]) -> dict[str, Any]:
    """批量追加文件条目（archive_unpack 解包完成后调用）。"""
    manifest = load_manifest(job_id)
    manifest["files"].extend(entries)
    _recalc_stats(manifest)
    save_manifest(job_id, manifest)
    return manifest


def append_history(job_id: str, action: str, detail: str = "") -> dict[str, Any]:
    manifest = load_manifest(job_id)
    manifest["history"].append({"ts": _now(), "action": action, "detail": detail})
    save_manifest(job_id, manifest)
    return manifest


def _recalc_stats(manifest: dict[str, Any]) -> None:
    files = manifest["files"]
    stats = manifest.setdefault("stats", {})
    stats["total"] = len(files)
    stats["by_ext"] = {}
    stats["by_category"] = {}
    stats["parsed"] = sum(1 for f in files if f.get("status") in (STATUS_PARSED, STATUS_EXTRACTED))
    stats["extracted"] = sum(1 for f in files if f.get("status") == STATUS_EXTRACTED)
    stats["failed"] = sum(1 for f in files if f.get("status") == STATUS_FAILED)
    for f in files:
        ext = f.get("ext") or ""
        stats["by_ext"][ext] = stats["by_ext"].get(ext, 0) + 1
        cat = f.get("category")
        if cat:
            stats["by_category"][cat] = stats["by_category"].get(cat, 0) + 1


def workspace_summary(job_id: str, max_files: int = 30) -> str:
    """生成给 LLM 的紧凑摘要（防上下文膨胀）。"""
    manifest = load_manifest(job_id)
    stats = manifest["stats"]
    lines = [
        f"工作区 job_id={job_id}",
        f"文件总数 {stats.get('total', 0)} | 已解析 {stats.get('parsed', 0)} | "
        f"已提取 {stats.get('extracted', 0)} | 失败 {stats.get('failed', 0)}",
        f"扩展名分布: {stats.get('by_ext', {})}",
    ]
    if stats.get("by_category"):
        lines.append(f"类别分布: {stats['by_category']}")
    files = manifest.get("files", [])[:max_files]
    for f in files:
        lines.append(
            f"- [{f.get('status')}] {f.get('rel_path')}"
            + (f" → {f.get('sorted_path')}" if f.get("sorted_path") else "")
            + (f" [err]{f.get('error')}" if f.get("error") else "")
        )
    if len(manifest.get("files", [])) > max_files:
        lines.append(f"… 其余 {len(manifest['files']) - max_files} 个文件省略（用 task_manage 查询明细）")
    return "\n".join(lines)


def list_workspaces() -> list[str]:
    """列出所有存在的 job_id（按创建时间倒序）。"""
    root = Path(settings.workspace_dir)
    if not root.exists():
        return []
    return sorted(
        (p.name for p in root.iterdir() if p.is_dir() and is_valid_job_id(p.name)),
        reverse=True,
    )


def delete_workspace(job_id: str) -> None:
    """删除整个工作区（cleanup 任务使用）。"""
    root = workspace_root(job_id)
    if root.exists():
        shutil.rmtree(root)
