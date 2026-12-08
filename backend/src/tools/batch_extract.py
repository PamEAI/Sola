"""batch_extract.py — 批量信息提取工具（独立通用能力）。

按对话给出的 fields 定义，对工作区/文件列表中的大量文件批量提取结构化 JSON：
主模型 → 备用模型降级链，单文件失败不阻塞整批；
逐文件写 results/{file_id}.json，完成后自动生成汇总 xlsx 并经 export_file() 交付。
"""

import asyncio
import json
import re
from pathlib import Path
from typing import Any, Optional
from uuid import uuid4

from langchain_core.messages import HumanMessage

from src.config import settings
from src.tools import _workspace as ws
from src.tools._parsers import IMAGE_EXTENSIONS, parse_file_rule_based, preprocess_image  # noqa: F401


def _extract_text_for_fields(file_path: str) -> str:
    """提取纯文本（供 LLM 提取字段用；图片返回空串走视觉分支）。"""
    result = parse_file_rule_based(file_path)
    return result.get("text", "")


async def _extract_with_model_chain(file_path: str, fields: list[dict], model_chain: list) -> dict:
    """按主→备模型链提取字段。返回 {fields, model_used} 或 {error}。"""
    is_image = Path(file_path).suffix.lower() in IMAGE_EXTENSIONS
    fields_hint = ", ".join(f"{f.get('name')}({f.get('description','')})" for f in fields) if fields else "请根据内容自行判断关键字段"
    last_err = ""
    for model in model_chain or []:
        try:
            if is_image:
                image_url = preprocess_image(file_path)
                prompt = (
                    f"请从这张图片中提取结构化信息，仅输出 JSON。需要提取的字段：{fields_hint}\n"
                    "如果找不到对应信息，使用空字符串。仅输出 JSON，不要解释。"
                )
                msg = HumanMessage(content=[
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": image_url}},
                ])
            else:
                text = _extract_text_for_fields(file_path)
                if not text:
                    return {"error": "无法从文件中提取文本"}
                prompt = (
                    "请从以下文档内容中提取结构化信息。仅输出一个 JSON 对象，不要输出解释或 markdown。\n"
                    f"需要提取的字段：{fields_hint}\n文档内容：\n{text[:12000]}\nJSON："
                )
                msg = HumanMessage(content=prompt)
            response = await model.ainvoke([msg])
            raw = str(response.content).strip()
            if raw.startswith("```"):
                raw = re.sub(r"^```(?:json)?\s*", "", raw)
                raw = re.sub(r"\s*```$", "", raw)
            fields_out = json.loads(raw)
            if not isinstance(fields_out, dict):
                fields_out = {"result": fields_out}
            return {"fields": fields_out, "model_used": getattr(model, "model_name", "")}
        except Exception as e:
            last_err = str(e)
    return {"error": last_err or "所有模型均失败"}


def build_summary_xlsx(job_id: str) -> Optional[str]:
    """聚合提取结果为 xlsx（results/汇总_{job_id}.xlsx）。"""
    import openpyxl

    manifest = ws.load_manifest(job_id)
    rows: list[dict] = []
    keys: set[str] = set()
    root = ws.workspace_root(job_id)
    for f in manifest.get("files", []):
        if f.get("status") != ws.STATUS_EXTRACTED:
            continue
        rpath = root / (f.get("result_path") or "")
        if not rpath.exists():
            continue
        try:
            data = json.loads(rpath.read_text(encoding="utf-8"))
        except Exception:
            continue
        if not isinstance(data, dict):
            continue
        row = {"文件": f["rel_path"]}
        for k, v in data.items():
            row[str(k)] = v if not isinstance(v, (dict, list)) else json.dumps(v, ensure_ascii=False)
            keys.add(str(k))
        rows.append(row)
    if not rows:
        return None

    wb = openpyxl.Workbook()
    sheet = wb.active
    sheet.title = "提取结果"
    headers = ["文件"] + sorted(keys)
    sheet.append(headers)
    for row in rows:
        sheet.append([row.get(h, "") for h in headers])
    out = root / "results" / f"汇总_{job_id}.xlsx"
    wb.save(out)
    return str(out)


async def batch_extract(
    job_id: Optional[str] = None,
    files: Optional[list[str]] = None,
    file_id: Optional[str] = None,
    fields: Optional[list[dict]] = None,
    file_filter: Optional[dict] = None,
    only_failed: bool = False,
    task_type: str = "extract",
    wait: bool = True,
    user_id: Optional[str] = None,
) -> dict[str, Any]:
    """批量信息提取（工具入口）。wait=true 同步等待结果；false 秒回 job_id/task_id。

    fields 兼容两种形态：list[dict]（[{name, description}]）或字符串
    （逗号分隔字段名，剧本 user_input 直接产出，如 "合同编号,甲方,金额"）。
    """
    from src.db.engine import async_session_maker
    from src.db.models import Task
    from src.tools.batch_parse import _resolve_input_paths
    from src.workers.pipeline_tasks import batch_extract_task

    # fields 字符串 → list[dict] 容错（兼容剧本 user_input 文本）
    if isinstance(fields, str):
        fields = [
            {"name": f.strip(), "description": f.strip()}
            for f in fields.replace("，", ",").split(",") if f.strip() and f.strip() != "无"
        ] or None

    # 1. 解析输入 → workspace
    if job_id:
        ws.load_manifest(job_id)
        source = {"type": "job", "ref": job_id}
    else:
        paths = await _resolve_input_paths(files=files, file_id=file_id, user_id=user_id)
        manifest = ws.create_workspace(source={"type": "files", "ref": [p for p, _ in paths]})
        job_id = manifest["job_id"]
        entries = [ws.make_file_entry(p, Path(p).stat().st_size) for p, _ in paths]
        if entries:
            ws.add_files(job_id, entries)

    # 2. Task 记录 + Celery
    task_id = str(uuid4())
    async with async_session_maker() as db:
        db.add(Task(
            id=task_id, user_id=user_id, type="batch_extract",
            status="pending", progress=0,
            stages={"step": "排队中", "job_id": job_id},
        ))
        await db.commit()
    batch_extract_task.delay(task_id=task_id, job_id=job_id, fields=fields or [], file_filter=file_filter, only_failed=only_failed, task_type=task_type)

    if not wait:
        return {"job_id": job_id, "task_id": task_id, "status": "pending"}

    # 3. 同步等待
    from src.tools._batch_utils import wait_task

    task = await wait_task(task_id, timeout=settings.batch_tool_timeout)
    manifest = ws.load_manifest(job_id)
    stats = manifest.get("stats", {})
    failed = [f for f in manifest.get("files", []) if f.get("status") == ws.STATUS_FAILED]
    result = {
        "job_id": job_id,
        "task_id": task_id,
        "total": stats.get("total", 0),
        "succeeded": stats.get("extracted", 0),
        "failed": [{"id": f["id"], "name": f["rel_path"], "error": f.get("error")} for f in failed][:50],
        "manifest_summary": ws.workspace_summary(job_id),
    }
    # 汇总文件（聚合 xlsx 由任务写入 stages.aggregate_file）
    if isinstance(task.get("stages"), dict) and task["stages"].get("aggregate_file"):
        result["summary_file"] = task["stages"]["aggregate_file"]
    return result
