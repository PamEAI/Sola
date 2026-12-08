"""file_sort_rename.py — 文件分拣重命名工具（独立通用能力，可选）。

三级分拣：
  1. 扩展名规则表（秒级，覆盖 80%+）
  2. 内容嗅探（magic bytes 校验真实类型 + 文本前 500 字符关键词判断）
  3. LLM 精读（仅对前两级无法归类者，每批 10 个，并发限流 sort_llm_concurrency）

重命名：内容标题 / LLM 建议 → 清洗非法字符 → 截断 60 字 → 冲突加 (1) 后缀。
dry_run=true 只出方案不落盘（供确认）；dry_run=false 实际执行。
新旧映射写入 manifest（可回溯），sorted_path 记录归类输出位置。
"""

import asyncio
import logging
import re
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

from src.config import settings
from src.tools import _workspace as ws

logger = logging.getLogger(__name__)

# ---------- 扩展名规则表 ----------
EXT_CATEGORY_RULES: dict[str, str] = {
    ".pdf": "文档", ".docx": "文档", ".doc": "文档", ".txt": "文档", ".md": "文档",
    ".jpg": "图片", ".jpeg": "图片", ".png": "图片", ".gif": "图片", ".bmp": "图片",
    ".webp": "图片", ".tiff": "图片", ".tif": "图片",
    ".xlsx": "表格", ".xls": "表格", ".csv": "表格",
    ".pptx": "演示", ".ppt": "演示",
    ".zip": "压缩包", ".rar": "压缩包", ".7z": "压缩包", ".tar": "压缩包", ".gz": "压缩包",
    ".mp3": "音频", ".wav": "音频", ".flac": "音频",
    ".mp4": "视频", ".mkv": "视频",
    ".html": "网页", ".htm": "网页",
    ".json": "数据", ".xml": "数据",
}

# magic bytes → 真实类型（用于扩展名与内容不一致时修正类别）
_MAGIC_RULES: list[tuple[bytes, str]] = [
    (b"%PDF", "pdf"),
    (b"\x89PNG", "png"),
    (b"\xff\xd8", "jpg"),
    (b"GIF8", "gif"),
    (b"BM", "bmp"),
    (b"RIFF", "webp"),
    (b"PK\x03\x04", "zip"),
    (b"\x1f\x8b", "gz"),
    (b"7z\xbc\xaf\x27\x1c", "7z"),
    (b"Rar!\x1a\x07", "rar"),
]
_MAGIC_TO_CATEGORY = {
    "pdf": "文档", "png": "图片", "jpg": "图片", "gif": "图片", "bmp": "图片", "webp": "图片",
    "zip": "压缩包", "gz": "压缩包", "7z": "压缩包", "rar": "压缩包",
}

# 文本关键词 → 类别（读前 500 字符判断）
TEXT_CATEGORY_KEYWORDS: dict[str, list[str]] = {
    "合同": ["合同", "甲方", "乙方", "签订", "条款"],
    "发票": ["发票", "发票号码", "价税合计", "税额"],
    "报告": ["报告", "摘要", "结论", "统计分析"],
    "简历": ["简历", "工作经历", "教育背景", "求职意向"],
    "会议纪要": ["会议纪要", "参会人员", "议题", "会议记录"],
    "通知": ["通知", "特此通知", "关于开展"],
    "方案": ["方案", "总体思路", "实施计划"],
}

_TEXT_EXTENSIONS = {".txt", ".md", ".csv", ".json", ".xml", ".html", ".htm", ".docx", ".doc"}

_ILLEGAL_CHARS = re.compile(r'[\\/:*?"<>|]')
_MAX_NAME_LEN = 60


# ---------- 三级分拣 ----------

def category_by_ext(ext: str) -> Optional[str]:
    return EXT_CATEGORY_RULES.get(ext.lower())


def sniff_magic_type(path: str) -> Optional[str]:
    """读取文件头识别真实类型。"""
    try:
        with open(path, "rb") as f:
            head = f.read(16)
    except OSError:
        return None
    for magic, ftype in _MAGIC_RULES:
        if head.startswith(magic):
            return ftype
    return None


def category_by_text(path: str) -> Optional[str]:
    """读取文本前 500 字符，按关键词归类。"""
    ext = Path(path).suffix.lower()
    try:
        if ext == ".docx":
            import mammoth
            with open(path, "rb") as f:
                text = mammoth.extract_raw_text(f).value or ""
        else:
            with open(path, "r", encoding="utf-8", errors="ignore") as f:
                text = f.read(500)
    except Exception:
        return None
    lower = text.lower()
    for cat, keywords in TEXT_CATEGORY_KEYWORDS.items():
        if any(k.lower() in lower for k in keywords):
            return cat
    return None


def classify_one(path: str, ext: str) -> str:
    """三级分拣单文件：扩展名 → magic 校验 → 文本关键词。返回类别。"""
    ext = ext.lower()

    # 1. 扩展名规则
    cat = category_by_ext(ext)
    if cat == "压缩包" or not cat:
        # 压缩包直接返回（内容嗅探无必要）
        return cat or "未分类"

    # 2. magic bytes 校验真实类型（修正伪装扩展名）
    real = sniff_magic_type(path)
    if real and real in _MAGIC_TO_CATEGORY:
        return _MAGIC_TO_CATEGORY[real]

    # 3. 文本关键词（仅文本类）
    if ext in _TEXT_EXTENSIONS or cat in ("文档",):
        text_cat = category_by_text(path)
        if text_cat:
            return text_cat

    return cat or "未分类"


# ---------- 重命名 ----------

def clean_filename(name: str) -> str:
    """清洗非法字符并截断。"""
    name = _ILLEGAL_CHARS.sub("_", name).strip().strip(".")
    if not name:
        return "未命名"
    return name[:_MAX_NAME_LEN]


def title_from_text(path: str) -> Optional[str]:
    """从文本文件首行提取标题（供 content_title 规则）。仅处理文本类扩展名。"""
    ext = Path(path).suffix.lower()
    if ext not in _TEXT_EXTENSIONS:
        return None
    try:
        if ext == ".docx":
            import mammoth
            with open(path, "rb") as f:
                text = mammoth.extract_raw_text(f).value or ""
        else:
            with open(path, "r", encoding="utf-8", errors="ignore") as f:
                text = f.read(500)
    except Exception:
        return None
    for line in text.splitlines():
        line = line.strip().strip("#").strip()
        if 2 <= len(line) <= _MAX_NAME_LEN:
            return line
    return None


def _dedupe(name: str, ext: str, used: set[str]) -> str:
    """同目录重名冲突：报告.pdf → 报告(1).pdf。"""
    base = name[:_MAX_NAME_LEN - len(ext)]
    candidate = f"{base}{ext}"
    n = 1
    while candidate.lower() in used:
        suffix = f"({n})"
        candidate = f"{base[: _MAX_NAME_LEN - len(suffix) - len(ext)]}{suffix}{ext}"
        n += 1
    used.add(candidate.lower())
    return candidate


def build_rename_plan(
    files: list[dict[str, Any]],
    rename_rule: str = "content_title",
    llm_suggestions: Optional[dict[str, dict]] = None,
    base_dir: Optional[str] = None,
) -> list[dict[str, Any]]:
    """根据归类结果与规则生成重命名方案（纯函数，可单测）。

    files: manifest 文件条目（含 category 预填）。
    base_dir: 工作区根目录（用于以相对路径读取文件内容取标题）。
    返回 [{id, old, new, category, rename_reason}]。
    """
    llm_suggestions = llm_suggestions or {}
    used: set[str] = set()
    plan: list[dict[str, Any]] = []
    today = datetime.now().strftime("%Y-%m-%d")

    for f in sorted(files, key=lambda x: x["rel_path"]):
        rel = f["rel_path"]
        old_name = Path(rel).name
        ext = Path(rel).suffix
        cat = f.get("category") or "未分类"

        # 1. LLM 建议优先
        sugg = llm_suggestions.get(rel)
        new_base: Optional[str] = None
        reason = ""
        read_path = str(Path(base_dir) / rel) if base_dir else rel
        if sugg and sugg.get("suggested_name"):
            new_base = clean_filename(sugg["suggested_name"])
            reason = "llm"
        elif rename_rule == "content_title" and ext.lower() in _TEXT_EXTENSIONS:
            title = title_from_text(read_path)
            if title:
                new_base = clean_filename(title)
                reason = "title"
        elif rename_rule == "date_type":
            new_base = f"{today}_{cat}"
            reason = "date_type"

        new_name = old_name
        if new_base:
            new_name = _dedupe(new_base, ext, used)
        else:
            used.add(old_name.lower())

        plan.append({
            "id": f["id"],
            "old": rel,
            "new": f"sorted/{cat}/{new_name}",
            "category": cat,
            "rename_reason": reason or "keep",
        })
    return plan


# ---------- LLM 精读（可 mock） ----------

async def _llm_classify(files: list[dict[str, Any]], feedback: Optional[str] = None) -> dict[str, dict]:
    """对无法归类/命名的文件做 LLM 精读。返回 {rel_path: {category, suggested_name}}。

    每批 10 个文件，合并「文件名 + 类型 + 前 200 字」为一次请求；并发限流。
    无可用模型或失败时返回空 dict（调用方降级）。
    """
    if not files or not settings.sort_llm_enabled:
        return {}

    from src.tools._fallback import resolve_chain

    sem = asyncio.Semaphore(settings.sort_llm_concurrency)
    results: dict[str, dict] = {}

    async def _one_batch(batch: list[dict[str, Any]]) -> None:
        async with sem:
            try:
                chain = await resolve_chain("sort_rename", fallback_names=None)
                if not chain:
                    return
                model = chain[0]
                items = []
                for f in batch:
                    preview = _preview_text(f["rel_path"], 200)
                    items.append(f"- 文件: {f['rel_path']}\n  类型: {f.get('ext', '')} | 内容预览: {preview[:200]}")
                prompt = (
                    "你是文件管理助手。请为以下文件判断最合适的类别（中文，二到四字，如：文档/图片/表格/"
                    "合同/发票/报告/简历/会议纪要/通知/方案/数据/音频/视频/压缩包/其他），"
                    "并建议一个简洁的保存文件名（不含扩展名，≤30字）。"
                    + (f"用户反馈调整意见: {feedback}\n" if feedback else "")
                    + "严格按 JSON 数组输出：[{\"file\": \"相对路径\", \"category\": \"类别\", \"name\": \"建议名\"}]\n\n"
                    + "\n".join(items)
                )
                resp = await model.ainvoke([{"type": "text", "text": prompt}])
                text = str(resp.content)
                import json as _json
                start, end = text.find("["), text.rfind("]")
                if start >= 0 and end > start:
                    for item in _json.loads(text[start:end + 1]):
                        if isinstance(item, dict) and item.get("file"):
                            results[item["file"]] = {
                                "category": str(item.get("category", ""))[:8],
                                "suggested_name": str(item.get("name", ""))[:40],
                            }
            except Exception as e:
                logger.debug(f"LLM 精读失败（降级为规则分类）: {e}")

    batches = [files[i:i + 10] for i in range(0, len(files), 10)]
    await asyncio.gather(*(_one_batch(b) for b in batches))
    return results


def _preview_text(path: str, limit: int) -> str:
    ext = Path(path).suffix.lower()
    try:
        if ext == ".docx":
            import mammoth
            with open(path, "rb") as f:
                return (mammoth.extract_raw_text(f).value or "")[:limit]
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            return f.read(limit)
    except Exception:
        return ""


# ---------- 工具入口 ----------

def _load_target_files(job_id: str) -> list[dict[str, Any]]:
    """加载待分拣文件：status=unpacked 且未被分拣过的。"""
    manifest = ws.load_manifest(job_id)
    return [f for f in manifest["files"] if f.get("status") in (ws.STATUS_UNPACKED, ws.STATUS_SORTED)]


async def file_sort_rename(
    job_id: Optional[str] = None,
    file_path: Optional[str] = None,
    file_id: Optional[str] = None,
    dry_run: bool = True,
    rename_rule: str = "content_title",
    feedback: Optional[str] = None,
    user_id: Optional[str] = None,
) -> dict[str, Any]:
    """文件分拣重命名（工具入口）。

    直接入口：file_path（目录或单文件）/ file_id；组合入口：job_id。
    dry_run=true 只返回方案；dry_run=false 实际创建 sorted/{category}/ 并移动文件。
    """
    # 1. 解析输入 → workspace
    if job_id:
        manifest = ws.load_manifest(job_id)
        files = _load_target_files(job_id)
    elif file_path or file_id:
        from src.tools.archive_unpack import resolve_input
        path, name = await resolve_input(file_path=file_path, file_id=file_id, user_id=user_id)
        manifest = ws.create_workspace(source={"type": "path", "ref": path})
        job_id = manifest["job_id"]
        if Path(path).is_dir():
            files = [
                ws.make_file_entry(str(p.relative_to(path)), p.stat().st_size)
                for p in Path(path).rglob("*") if p.is_file()
            ]
        else:
            files = [ws.make_file_entry(name, Path(path).stat().st_size)]
        if files:
            ws.add_files(job_id, files)
    else:
        raise ValueError("必须提供 job_id 或 file_path / file_id 之一")

    if not files:
        return {"job_id": job_id, "preview": [], "stats": {"total": 0, "moved": 0}, "executed": not dry_run}

    # 2. 三级分拣（先规则，后 LLM 补漏）
    for f in files:
        f["category"] = classify_one(f["rel_path"], f.get("ext", ""))
    need_llm = [f for f in files if f.get("category") == "未分类"]
    llm_suggestions = await _llm_classify(need_llm, feedback)
    for rel, sugg in llm_suggestions.items():
        for f in files:
            if f["rel_path"] == rel and sugg.get("category"):
                f["category"] = sugg["category"]

    # 3. 生成重命名方案
    plan = build_rename_plan(files, rename_rule=rename_rule, llm_suggestions=llm_suggestions, base_dir=str(ws.workspace_root(job_id)))

    # 4. dry_run=false 时执行
    moved = 0
    if not dry_run:
        root = ws.workspace_root(job_id)
        for item in plan:
            src = root / item["old"]
            if not src.exists():
                continue
            dst = root / item["new"]
            dst.parent.mkdir(parents=True, exist_ok=True)
            try:
                shutil.move(str(src), str(dst))
                moved += 1
                ws.update_file_status(
                    job_id, item["id"],
                    category=item["category"], new_name=Path(item["new"]).name,
                    sorted_path=item["new"], rel_path=item["new"], status=ws.STATUS_SORTED,
                )
            except OSError as e:
                logger.warning(f"移动失败 {item['old']}: {e}")
        ws.append_history(job_id, ws.ACTION_SORT, f"分拣 {moved} 个文件")

    return {
        "job_id": job_id,
        "preview": plan,
        "stats": {"total": len(files), "moved": moved},
        "executed": not dry_run,
    }
