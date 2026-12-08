import json
import os
import re
from pathlib import Path
from typing import Optional

from langchain_core.tools import tool
from langchain_core.messages import HumanMessage

from src.tools._model_resolver import get_chat_model_for_task
from src.tools.image_preprocessor import preprocess_image


def _extract_text_from_file(file_path: str) -> str:
    """Best-effort text extraction for common document types."""
    path = Path(file_path)
    suffix = path.suffix.lower()

    if suffix in {".txt", ".md", ".json", ".csv"}:
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            return f.read()

    if suffix == ".docx":
        try:
            import docx
            doc = docx.Document(path)
            return "\n".join(p.text for p in doc.paragraphs)
        except Exception:
            return ""

    if suffix in {".pdf"}:
        try:
            import fitz
            doc = fitz.open(path)
            return "\n".join(page.get_text() for page in doc)
        except Exception:
            return ""

    if suffix in {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp"}:
        # For images we rely on the vision branch below.
        return ""

    return ""


async def _extract_with_llm(text: str, fields_hint: str) -> dict:
    """Ask an LLM to extract structured fields from text and return JSON."""
    llm = await get_chat_model_for_task(
        task_type="extract",
        fallback_names=["qwen3.5:9b", "qwen3.5:4b"],
        temperature=0.1,
    )
    if not llm:
        return {"error": "未找到可用的 extract 模型，请在模型路由中配置"}

    prompt = f"""请从以下文档内容中提取结构化信息。
要求：
- 仅输出一个 JSON 对象，不要输出任何解释、markdown 代码块或其他内容。
- 如果字段找不到对应信息，使用空字符串 "" 或 null。
- 需要提取的字段：{fields_hint or '请根据内容自行判断关键字段'}

文档内容：
{text[:12000]}

JSON："""

    response = await llm.ainvoke([HumanMessage(content=prompt)])
    raw = str(response.content).strip()

    # Remove markdown code fences if present
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\s*", "", raw)
        raw = re.sub(r"\s*```$", "", raw)

    try:
        fields = json.loads(raw)
    except Exception:
        fields = {"raw_response": raw}

    if not isinstance(fields, dict):
        fields = {"result": fields}

    return fields


async def _extract_from_image(file_path: str, fields_hint: str) -> dict:
    """Use a vision model to extract structured fields from an image."""
    from pathlib import Path

    image_url = preprocess_image(file_path)

    llm = await get_chat_model_for_task(
        task_type="image_understanding",
        fallback_names=["MiniCPM-V:latest", "qwen3.5:4b", "qwen3.5:9b"],
        temperature=0.1,
    )
    if not llm:
        return {"error": "未找到可用的 image_understanding 视觉模型，请在模型路由中配置"}

    prompt = f"""请从这张图片中提取结构化信息，仅输出 JSON。
需要提取的字段：{fields_hint or '请根据内容自行判断关键字段'}
如果找不到对应信息，使用空字符串 "" 或 null。
仅输出 JSON，不要解释。"""

    response = await llm.ainvoke([
        HumanMessage(content=[
            {"type": "text", "text": prompt},
            {"type": "image_url", "image_url": {"url": image_url}},
        ])
    ])
    raw = str(response.content).strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\s*", "", raw)
        raw = re.sub(r"\s*```$", "", raw)
    try:
        return json.loads(raw)
    except Exception:
        return {"raw_response": raw}


@tool
async def information_extract(
    file_path: str,
    template_id: Optional[str] = None,
    fields_hint: str = "",
) -> dict:
    """从文档中提取结构化信息。支持文本、PDF、Word、图片等格式。"""
    if not os.path.exists(file_path):
        return {"error": f"文件不存在: {file_path}"}

    path = Path(file_path)
    suffix = path.suffix.lower()

    is_image = suffix in {".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp"}

    if is_image:
        fields = await _extract_from_image(file_path, fields_hint)
    else:
        text = _extract_text_from_file(file_path)
        if not text:
            return {"error": "无法从文件中提取文本", "file_path": file_path}
        fields = await _extract_with_llm(text, fields_hint)

    return {
        "file_path": file_path,
        "template_id": template_id,
        "fields": fields,
        "method": "information_extract",
    }
