"""archive_unpack.py — 压缩包解包工具（独立通用能力）。

支持 zip / tar / tar.gz / tgz / 7z / rar，解包到 workspace 的 inbox/ 目录。
安全校验（全部强制）：
- Zip Slip：逐条目校验解算后绝对路径必须位于目标目录内
- 压缩炸弹：累加条目未压缩大小与文件数，超限拒绝
- 加密检测：zip flag_bits / 7z / rar 探测，返回 need_password
- 危险扩展名：可执行/脚本文件隔离不落地，记入 skipped

核心逻辑 unpack_archive() 为纯函数（不依赖 DB / Celery），
Celery 任务（pipeline_tasks.unpack_archive_task）与工具函数均复用它。
"""

import logging
import os
import shutil
import tarfile
import zipfile
from pathlib import Path
from typing import Any, Optional
from uuid import uuid4

from sqlalchemy import select

from src.config import settings
from src.tools import _workspace as ws
from src.utils.file_validation import FORBIDDEN_EXTENSIONS

logger = logging.getLogger(__name__)

ARCHIVE_EXTENSIONS = {".zip", ".tar", ".tar.gz", ".tgz", ".7z", ".rar", ".tar.bz2", ".tbz2", ".tar.xz", ".txz"}
_MAX_RECURSIVE_DEPTH = 2


def _is_archive(ext: str) -> bool:
    ext = ext.lower()
    return ext in ARCHIVE_EXTENSIONS or ext.endswith((".tar.gz", ".tar.bz2", ".tar.xz"))


def _decode_zip_filename(name: str, flag_bits: int) -> str:
    """还原 Windows 中文压缩包内的 GBK 文件名。

    Python zipfile 对未设置 UTF-8 flag（0x800）的条目按 cp437 解码文件名，
    中文 Windows 压缩的包内文件名实际是 GBK，需还原原始字节再按 GBK 解码，
    否则出现「Agent工具配置说明.md → Agent╣ñ╛▀┼Σ╓├╦╡├≈.md」乱码。
    解码失败（名字本为 ASCII / UTF-8 等）时原样返回。
    """
    if flag_bits & 0x800:
        return name
    if name.isascii():
        return name
    try:
        raw = name.encode("cp437")
    except UnicodeEncodeError:
        return name
    try:
        return raw.decode("gbk")
    except UnicodeDecodeError:
        return name


def _fix_surrogate_name(name: str) -> str:
    """修复 tar 内 GBK 文件名（tarfile 按 utf-8+surrogateescape 解码后残留 \\udcxx）。"""
    if not any(0xDC80 <= ord(c) <= 0xDCFF for c in name):
        return name
    try:
        return name.encode("utf-8", "surrogateescape").decode("gbk")
    except (UnicodeEncodeError, UnicodeDecodeError):
        return name


def _safe_dest(root: Path, arcname: str) -> Path:
    """计算条目解压目标路径并做 Zip Slip 校验。"""
    norm = arcname.replace("\\", "/")
    while norm.startswith("/"):
        norm = norm[1:]
    norm = norm.replace(":", "")
    dest = (root / norm).resolve()
    root_resolved = root.resolve()
    if not (dest == root_resolved or root_resolved in dest.parents):
        raise ValueError(f"Zip Slip 拦截: 条目路径越界 {arcname!r}")
    return dest


def _check_bomb(total_uncompressed: int, file_count: int) -> None:
    if total_uncompressed > settings.unpack_max_bytes:
        raise ValueError(
            f"压缩炸弹拦截: 累计未压缩大小 {total_uncompressed / 1024**3:.1f}GB "
            f"超过上限 {settings.unpack_max_bytes / 1024**3:.0f}GB"
        )
    if file_count > settings.unpack_max_files:
        raise ValueError(f"压缩炸弹拦截: 文件数 {file_count} 超过上限 {settings.unpack_max_files}")


class _NeedPassword(Exception):
    """内部信号：需要密码才能继续解压。"""


def _scan_zip(zf: zipfile.ZipFile) -> dict[str, Any]:
    encrypted = False
    total = 0
    count = 0
    for info in zf.infolist():
        if info.flag_bits & 0x1:
            encrypted = True
        total += info.file_size
        count += 1
        _check_bomb(total, count)
    return {"encrypted": encrypted}


def _unpack_zip(zf_path: Path, dest: Path, password: Optional[str]) -> tuple[list[dict], list[dict]]:
    extracted: list[dict] = []
    skipped: list[dict] = []
    with zipfile.ZipFile(zf_path) as zf:
        if _scan_zip(zf)["encrypted"] and not password:
            raise _NeedPassword()
        pwd = password.encode() if password else None
        for info in zf.infolist():
            if info.is_dir():
                continue
            # GBK 文件名还原（Windows 中文 zip），避免乱码路径
            name = _decode_zip_filename(info.filename, info.flag_bits)
            dest_path = _safe_dest(dest, name)
            ext = dest_path.suffix.lower().lstrip(".")
            if ext in FORBIDDEN_EXTENSIONS:
                skipped.append({"path": name, "reason": f"危险扩展名 .{ext} 已隔离"})
                continue
            dest_path.parent.mkdir(parents=True, exist_ok=True)
            try:
                with zf.open(info, pwd=pwd) as src, open(dest_path, "wb") as out:
                    shutil.copyfileobj(src, out)
            except RuntimeError as e:
                if "Bad password" in str(e) or "encrypted" in str(e).lower():
                    raise _NeedPassword()
                raise
            extracted.append({"path": name, "size": info.file_size})
    return extracted, skipped


def _unpack_tar(tf_path: Path, dest: Path) -> tuple[list[dict], list[dict]]:
    extracted: list[dict] = []
    skipped: list[dict] = []
    total = 0
    count = 0
    with tarfile.open(tf_path) as tf:
        for member in tf.getmembers():
            if not member.isfile():
                continue
            total += member.size
            count += 1
            _check_bomb(total, count)
            # tar 内 GBK 文件名还原（Windows 压缩 tar/tar.gz）
            name = _fix_surrogate_name(member.name)
            dest_path = _safe_dest(dest, name)
            ext = dest_path.suffix.lower().lstrip(".")
            if ext in FORBIDDEN_EXTENSIONS:
                skipped.append({"path": name, "reason": f"危险扩展名 .{ext} 已隔离"})
                continue
            dest_path.parent.mkdir(parents=True, exist_ok=True)
            with tf.extractfile(member) as src:
                with open(dest_path, "wb") as out:
                    shutil.copyfileobj(src, out)
            extracted.append({"path": name, "size": member.size})
    return extracted, skipped


def _unpack_7z(p7_path: Path, dest: Path, password: Optional[str]) -> tuple[list[dict], list[dict]]:
    try:
        import py7zr
    except ImportError:
        raise RuntimeError("py7zr 未安装: pip install py7zr")
    extracted: list[dict] = []
    skipped: list[dict] = []
    try:
        with py7zr.SevenZipFile(p7_path, mode="r", password=password) as z:
            names = z.getnames()
            infos = z.list() if hasattr(z, "list") else []
            size_map = {i.filename: i.uncompressed for i in infos} if infos else {}
            total = sum(size_map.values())
            _check_bomb(total, len(names))
            z.extractall(path=dest)
    except Exception as e:
        if any(k in str(e).lower() for k in ("password", "encrypted", "need password")):
            raise _NeedPassword()
        raise
    for f in dest.rglob("*"):
        if f.is_file():
            if f.suffix.lower().lstrip(".") in FORBIDDEN_EXTENSIONS:
                skipped.append({"path": str(f.relative_to(dest)), "reason": "危险扩展名已隔离"})
                f.unlink()
            else:
                extracted.append({"path": str(f.relative_to(dest)), "size": f.stat().st_size})
    return extracted, skipped


def _unpack_rar(rar_path: Path, dest: Path, password: Optional[str]) -> tuple[list[dict], list[dict]]:
    try:
        import rarfile
    except ImportError:
        raise RuntimeError("rarfile 未安装: pip install rarfile（需系统 unrar/unar）")
    extracted: list[dict] = []
    skipped: list[dict] = []
    with rarfile.RarFile(rar_path, pwd=password) as rf:
        infos = rf.infolist()
        for info in infos:
            if info.isdir():
                continue
            _check_bomb(info.file_size, len(infos))
            dest_path = _safe_dest(dest, info.filename)
            ext = dest_path.suffix.lower().lstrip(".")
            if ext in FORBIDDEN_EXTENSIONS:
                skipped.append({"path": info.filename, "reason": f"危险扩展名 .{ext} 已隔离"})
                continue
            dest_path.parent.mkdir(parents=True, exist_ok=True)
            try:
                with rf.open(info) as src, open(dest_path, "wb") as out:
                    shutil.copyfileobj(src, out)
            except Exception as e:
                if "password" in str(e).lower():
                    raise _NeedPassword()
                raise
            extracted.append({"path": info.filename, "size": info.file_size})
    return extracted, skipped


def unpack_archive(
    archive_path: str,
    dest_dir: str,
    password: Optional[str] = None,
    recursive_depth: int = 1,
) -> dict[str, Any]:
    """解压单个压缩包到 dest_dir（纯函数，可独立测试）。

    返回: {extracted: [{path,size}], skipped: [{path,reason}], need_password: bool}
    """
    src = Path(archive_path)
    dest = Path(dest_dir)
    dest.mkdir(parents=True, exist_ok=True)
    results: dict[str, Any] = {"extracted": [], "skipped": [], "need_password": False}

    def _recurse(path: Path, depth: int) -> None:
        ext = path.suffix.lower()
        name = path.name.lower()
        try:
            if ext == ".zip":
                extracted, skipped = _unpack_zip(path, dest, password)
            elif ext == ".tar" or name.endswith((".tar.gz", ".tgz", ".tar.bz2", ".tbz2", ".tar.xz", ".txz")):
                extracted, skipped = _unpack_tar(path, dest)
            elif ext == ".7z":
                extracted, skipped = _unpack_7z(path, dest, password)
            elif ext == ".rar":
                extracted, skipped = _unpack_rar(path, dest, password)
            else:
                raise ValueError(f"不支持的压缩格式: {ext}")
        except _NeedPassword:
            results["need_password"] = True
            return

        results["extracted"].extend(extracted)
        results["skipped"].extend(skipped)

        if depth < max(1, min(recursive_depth, _MAX_RECURSIVE_DEPTH)):
            for f in sorted(dest.iterdir()):
                if f.is_file() and _is_archive(f.suffix):
                    _recurse(f, depth + 1)
                    try:
                        f.unlink()
                    except OSError:
                        pass

    _recurse(src, 1)
    return results


async def resolve_input(
    file_path: Optional[str] = None,
    file_id: Optional[str] = None,
    user_id: Optional[str] = None,
) -> tuple[str, Optional[str]]:
    """解析输入：file_path 或 file_id → (绝对文件路径, 文件名)。

    白名单：agent-uploads 目录、批处理工作区 workspace 目录与 ALLOWED_LOCAL_DIRS。
    workspace 是工具链自己的中间区（解压/分拣产物），必须允许回读，
    否则解压后无法对包内文件做后续处理（2026-08-09 实际案例修复）。
    """
    if file_path:
        p = Path(file_path).expanduser().resolve()
        allowed = [
            Path(settings.agent_uploads_dir).resolve(),
            Path(settings.workspace_dir).resolve(),
        ]
        for d in (settings.allowed_local_dirs or "").split(","):
            d = d.strip()
            if d:
                allowed.append(Path(d).resolve())
        if not any(p == root or root in p.parents for root in allowed):
            raise ValueError(
                f"路径不在允许的白名单目录内（agent-uploads / workspace / ALLOWED_LOCAL_DIRS）: {p}"
            )
        if not p.exists():
            raise ValueError(f"文件不存在: {p}")
        return str(p), p.name

    if file_id:
        from src.db.engine import async_session_maker
        from src.db.models import Document

        async with async_session_maker() as db:
            stmt = select(Document).where(Document.id == file_id, Document.source == "agent_chat")
            if user_id:
                stmt = stmt.where(Document.user_id == user_id)
            doc = (await db.execute(stmt)).scalar_one_or_none()
            if not doc:
                raise ValueError(f"文件不存在: file_id={file_id}")
            if not os.path.exists(doc.file_path):
                raise ValueError(f"物理文件已丢失: {doc.file_path}")
            return doc.file_path, doc.filename

    raise ValueError("必须提供 file_path 或 file_id 之一")


async def archive_unpack(
    file_path: Optional[str] = None,
    file_id: Optional[str] = None,
    job_id: Optional[str] = None,
    password: Optional[str] = None,
    recursive_depth: int = 1,
    wait: bool = True,
    user_id: Optional[str] = None,
) -> dict[str, Any]:
    """解压压缩包到工作区（工具入口，独立通用能力）。

    直接入口：file_path / file_id；组合入口：job_id（续用已有 workspace）。
    wait=true 同步等待任务完成并返回完整结果；wait=false 秒回 job_id/task_id。
    """
    from src.db.engine import async_session_maker
    from src.db.models import Task
    from src.workers.pipeline_tasks import unpack_archive_task  # 延迟导入避免循环

    # 1. 解析输入 → workspace
    if job_id:
        ws.load_manifest(job_id)  # 校验存在
        source_file = None
        source = {"type": "job", "ref": job_id}
    else:
        source_file, filename = await resolve_input(file_path=file_path, file_id=file_id, user_id=user_id)
        source = {"type": "archive", "ref": source_file}
        manifest = ws.create_workspace(source=source)
        job_id = manifest["job_id"]

    # 2. 创建 Task 记录并提交 Celery
    task_id = str(uuid4())
    async with async_session_maker() as db:
        db.add(Task(
            id=task_id, user_id=user_id, type="archive_unpack",
            status="pending", progress=0, stages={"step": "排队中"},
        ))
        await db.commit()
    unpack_archive_task.delay(task_id=task_id, job_id=job_id, source_file=source_file, password=password, recursive_depth=recursive_depth)

    if not wait:
        return {"job_id": job_id, "task_id": task_id, "status": "pending", "need_password": False}

    # 3. 同步等待
    from src.tools._batch_utils import wait_task

    task = await wait_task(task_id, timeout=settings.batch_tool_timeout)
    manifest = ws.load_manifest(job_id)
    files = manifest.get("files", [])
    by_ext: dict[str, int] = {}
    for f in files:
        by_ext[f.get("ext", "")] = by_ext.get(f.get("ext", ""), 0) + 1
    return {
        "job_id": job_id,
        "task_id": task_id,
        "total_files": len(files),
        "by_ext": by_ext,
        "need_password": task.get("error_msg", "").startswith("需要密码") if task.get("status") == "failed" else False,
        "manifest_summary": ws.workspace_summary(job_id),
    }
