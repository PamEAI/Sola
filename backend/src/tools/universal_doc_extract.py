"""通用多页文档视觉提取工具。

融合 Universal Doc Agent 的两阶段提取策略：
- Phase 1: 全页速览，输出每页摘要与相关度评分
- Phase 2: 按相关度排序，分批精准提取结构化 JSON

同时引入：
- 图片预处理（压缩/格式统一/可选增强）
- 并发控制（semaphore）
- 主备模型故障转移与状态保持
- 结果 metadata（相关度、fallback 使用情况）
"""

import asyncio
import base64
import io
import json
import logging
import os
import re
import tempfile
import uuid
from pathlib import Path
from typing import Any, Optional

import fitz  # pymupdf
from langchain_core.messages import HumanMessage
from langchain_core.tools import tool
from PIL import Image

from src.config import settings
from src.tools._model_resolver import get_primary_and_fallback_models
from src.tools.image_preprocessor import preprocess_image

logger = logging.getLogger(__name__)

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp"}

# 默认运行参数
DEFAULT_SEMAPHORE = 5
DEFAULT_BATCH_SIZE = 3
DEFAULT_FALLBACK_THRESHOLD = 2
DEFAULT_PHASE1_PROMPT = """快速分析这页文档。

请输出JSON格式：
{
    "summary": "这页的主要内容（30字内）",
    "relevance_score": 0.0-1.0,
    "key_elements": ["元素1", "元素2"]
}"""


def _load_document_images(file_path: str) -> list[str]:
    """把 PDF 或图片转成图片路径列表（PDF 会渲染为临时 PNG）。"""
    path = Path(file_path)
    ext = path.suffix.lower()

    if ext in IMAGE_EXTENSIONS:
        return [str(path)]

    if ext == ".pdf":
        return _pdf_pages_to_images(str(path))

    raise ValueError(f"不支持的文件格式: {ext}")


def _pdf_pages_to_images(file_path: str) -> list[str]:
    """把 PDF 每页渲染为临时图片文件，返回路径列表。"""
    temp_dir = Path(settings.temp_dir)
    temp_dir.mkdir(parents=True, exist_ok=True)

    doc = fitz.open(file_path)
    image_paths: list[str] = []
    try:
        for i, page in enumerate(doc):
            pix = page.get_pixmap(dpi=200)
            temp_path = temp_dir / f"sola_pdf_{uuid.uuid4().hex}_page_{i}.png"
            pix.save(str(temp_path))
            image_paths.append(str(temp_path))
    finally:
        doc.close()

    return image_paths


def _extract_json(text: str) -> Optional[dict]:
    """从模型输出中提取 JSON。"""
    raw = text.strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\s*", "", raw)
        raw = re.sub(r"\s*```$", "", raw)
    try:
        return json.loads(raw)
    except Exception:
        return None


async def _invoke_vision_model(model, image_url: str, text_prompt: str) -> str:
    """调用 vision 模型返回文本。"""
    message = HumanMessage(
        content=[
            {"type": "text", "text": text_prompt},
            {"type": "image_url", "image_url": {"url": image_url}},
        ]
    )
    response = await model.ainvoke([message])
    return str(response.content)


def _merge_results(results: list[dict]) -> dict:
    """合并多批次提取结果。"""
    if not results:
        return {}
    if len(results) == 1:
        return results[0].get("data", {})

    merged: dict[str, Any] = {}
    for r in results:
        data = r.get("data", {})
        for key, value in data.items():
            if key not in merged:
                merged[key] = value
            elif isinstance(merged[key], list) and isinstance(value, list):
                # 列表去重合并（转为字符串再比较）
                existing = {str(x) for x in merged[key]}
                new_items = [x for x in value if str(x) not in existing]
                merged[key].extend(new_items)
            # 非列表值：已有则保留，避免后续批次覆盖前面更相关页的结果
    return merged


@tool
async def universal_doc_extract(
    file_path: str,
    fields_hint: str = "",
    semaphore_size: int = DEFAULT_SEMAPHORE,
    batch_size: int = DEFAULT_BATCH_SIZE,
    fallback_threshold: int = DEFAULT_FALLBACK_THRESHOLD,
) -> dict:
    """对多页 PDF/图片进行两阶段视觉信息提取，返回结构化结果与每页分析 metadata。

    Args:
        file_path: PDF 或图片路径
        fields_hint: 希望提取的字段/信息描述
        semaphore_size: Phase 1 最大并发数
        batch_size: Phase 2 每批处理的页数
        fallback_threshold: 主模型连续失败多少次后切换备用
    """
    if not os.path.exists(file_path):
        return {"error": f"文件不存在: {file_path}"}

    path = Path(file_path)
    ext = path.suffix.lower()
    if ext not in IMAGE_EXTENSIONS and ext != ".pdf":
        return {"error": f"不支持的文件格式: {ext}"}

    # 1. 加载文档为图片列表
    try:
        image_paths = _load_document_images(file_path)
    except Exception as e:
        return {"error": f"文档加载失败: {e}"}

    if not image_paths:
        return {"error": "文档中没有可识别的页面"}

    # 2. 预处理所有图片
    image_urls: list[str] = []
    for p in image_paths:
        try:
            image_urls.append(preprocess_image(p))
        except Exception as e:
            logger.warning(f"图片预处理失败，跳过该页: {e}")

    if not image_urls:
        return {"error": "所有页面预处理均失败"}

    # 3. 获取主/备模型
    primary_model, fallback_model = await get_primary_and_fallback_models(
        task_type="extract",
        fallback_names=["qwen3.5:9b", "qwen3.5:4b"],
        temperature=0.1,
    )
    if not primary_model:
        return {"error": "未找到可用的 extract 模型，请在模型路由中配置"}

    # 4. 状态初始化
    semaphore = asyncio.Semaphore(semaphore_size)
    primary_failures = 0
    using_fallback = False

    # 5. Phase 1: 全页速览
    async def _phase1_scan(idx: int, image_url: str) -> dict:
        nonlocal primary_failures, using_fallback

        async with semaphore:
            prompt = f"""快速分析这页文档。用户需要：{fields_hint or '提取文档中的关键信息'}

{DEFAULT_PHASE1_PROMPT}"""

            # 决定使用主模型还是备用模型
            force_fallback = using_fallback or (
                fallback_model and primary_failures >= fallback_threshold
            )
            model = fallback_model if force_fallback else primary_model
            from_fallback = model is fallback_model

            try:
                raw = await _invoke_vision_model(model, image_url, prompt)
                data = _extract_json(raw) or {}

                if from_fallback:
                    using_fallback = True
                elif primary_failures > 0:
                    # 主模型恢复成功，重置失败计数
                    primary_failures = 0

                return {
                    "page_num": idx + 1,
                    "summary": data.get("summary", ""),
                    "relevance_score": float(data.get("relevance_score", 0.5)),
                    "key_elements": data.get("key_elements", []),
                    "used_fallback": from_fallback,
                }
            except Exception as e:
                if not from_fallback:
                    primary_failures += 1
                logger.warning(f"Phase 1 page {idx + 1} failed: {e}")
                return {
                    "page_num": idx + 1,
                    "summary": "",
                    "relevance_score": 0.0,
                    "key_elements": [],
                    "used_fallback": False,
                    "error": str(e),
                }

    phase1_tasks = [_phase1_scan(i, url) for i, url in enumerate(image_urls)]
    page_metadata = await asyncio.gather(*phase1_tasks)

    # 6. Phase 2: 按相关度排序，分批精准提取
    sorted_indices = sorted(
        range(len(page_metadata)),
        key=lambda i: page_metadata[i]["relevance_score"],
        reverse=True,
    )

    context = "\n".join([
        f"第{m['page_num']}页(相关度{m['relevance_score']:.2f}): {m['summary']}"
        for m in page_metadata
    ])

    all_results: list[dict] = []

    for batch_start in range(0, len(sorted_indices), batch_size):
        batch_indices = sorted_indices[batch_start : batch_start + batch_size]

        content_parts: list[dict] = [
            {
                "type": "text",
                "text": f"基于以下文档概览:\n{context}\n\n请详细提取以下页面的信息:",
            }
        ]
        for idx in batch_indices:
            content_parts.append({"type": "text", "text": f"\n--- 第{idx + 1}页 ---"})
            content_parts.append({"type": "image_url", "image_url": {"url": image_urls[idx]}})

        content_parts.append({
            "type": "text",
            "text": f"\n提取要求: {fields_hint or '提取文档中的关键字段'}\n\n请严格按照要求输出JSON格式结果。",
        })

        model = fallback_model if using_fallback else primary_model
        from_fallback = model is fallback_model

        try:
            message = HumanMessage(content=content_parts)
            response = await model.ainvoke([message])
            raw = str(response.content)
            data = _extract_json(raw)
            if data:
                all_results.append({
                    "pages": [idx + 1 for idx in batch_indices],
                    "data": data,
                    "from_fallback": from_fallback,
                })
        except Exception as e:
            logger.error(f"Phase 2 batch extraction failed: {e}")
            continue

    # 7. 合并结果
    merged_result = _merge_results(all_results)

    return {
        "file_path": file_path,
        "fields_hint": fields_hint,
        "result": merged_result,
        "metadata": {
            "total_pages": len(image_urls),
            "used_fallback": using_fallback,
            "primary_failures_before_fallback": primary_failures if using_fallback else 0,
            "page_analysis": [
                {
                    "page_num": m["page_num"],
                    "relevance": m["relevance_score"],
                    "summary": m["summary"],
                    "used_fallback": m["used_fallback"],
                }
                for m in page_metadata
            ],
        },
        "method": "universal_doc_extract",
    }
