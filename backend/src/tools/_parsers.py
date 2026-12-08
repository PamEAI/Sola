"""_parsers.py — 公共文件解析器矩阵（batch_parse 等批处理工具复用）。

规则解析器优先（免费且稳定）：PDF→pymupdf、DOCX→mammoth、Excel→pandas、
纯文本直接读取；图片/扫描件走 vision 主模型（调用方传入模型链）。
与 document_parse.py 的逻辑同源（计划 v2.0 D4：抽取公共模块）。
"""

import logging
from pathlib import Path
from typing import Any, Optional

from langchain_core.messages import HumanMessage

from src.tools.image_preprocessor import preprocess_image

logger = logging.getLogger(__name__)

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp", ".tiff", ".tif"}
TEXT_EXTENSIONS = {".txt", ".md", ".markdown", ".csv", ".json", ".xml", ".html", ".htm"}


def _extract_pdf_text(file_path: str) -> str:
    try:
        import fitz  # pymupdf
        doc = fitz.open(file_path)
        parts = [page.get_text() for page in doc]
        doc.close()
        return "\n\n".join(parts)
    except Exception as e:
        return f"[PDF 解析失败: {e}]"


def _extract_docx_markdown(file_path: str) -> str:
    try:
        import mammoth
        with open(file_path, "rb") as f:
            result = mammoth.convert_to_markdown(f)
            return result.value or "[DOCX 内容为空]"
    except Exception as e:
        return f"[DOCX 转换失败: {e}]"


def _extract_excel_markdown(file_path: str) -> str:
    try:
        import pandas as pd
        xl = pd.ExcelFile(file_path)
        parts = []
        for sheet_name in xl.sheet_names:
            df = pd.read_excel(file_path, sheet_name=sheet_name)
            if df.empty:
                parts.append(f"## Sheet: {sheet_name}\n\n[空工作表]")
                continue
            df = df.ffill()
            parts.append(f"## Sheet: {sheet_name}\n\n{df.to_markdown(index=False)}")
        return "\n\n".join(parts)
    except Exception as e:
        return f"[Excel 转换失败: {e}]"


async def _extract_image_text(file_path: str, model=None) -> str:
    """使用 vision 模型提取图片文字（model 由调用方提供降级链）。"""
    image_url = preprocess_image(file_path)
    if not model:
        return "[图片解析失败: 无可用 vision 模型]"
    try:
        message = HumanMessage(
            content=[
                {"type": "text", "text": "请详细描述这张图片中的所有文字内容和视觉信息。保持原有排版，直接输出文字。"},
                {"type": "image_url", "image_url": {"url": image_url}},
            ]
        )
        response = await model.ainvoke([message])
        return str(response.content)
    except Exception as e:
        return f"[图片解析失败: {e}]"


def parse_file_rule_based(file_path: str) -> dict[str, Any]:
    """规则解析器（不调用 LLM）。返回 {text, method, fileType}。

    图片类返回 text="" 且 method="vision"（由调用方走视觉模型链）。
    """
    path = Path(file_path)
    suffix = path.suffix.lower()

    if suffix in TEXT_EXTENSIONS:
        with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
            return {"text": f.read(), "method": "text", "fileType": "text"}

    if suffix == ".pdf":
        text = _extract_pdf_text(file_path)
        if text.startswith("[PDF 解析失败"):
            return {"text": text, "method": "pdf", "fileType": "pdf", "error": text}
        return {"text": text, "method": "pymupdf", "fileType": "pdf"}

    if suffix in {".docx", ".doc"}:
        return {"text": _extract_docx_markdown(file_path), "method": "mammoth", "fileType": "docx"}

    if suffix in {".xlsx", ".xls"}:
        return {"text": _extract_excel_markdown(file_path), "method": "pandas", "fileType": "excel"}

    if suffix in IMAGE_EXTENSIONS:
        return {"text": "", "method": "vision", "fileType": "image"}

    return {"text": "", "method": "unknown", "fileType": suffix.lstrip(".") or "unknown", "error": f"不支持的格式 {suffix}"}


async def parse_file_with_fallback(
    file_path: str,
    model_chain: Optional[list] = None,
) -> dict[str, Any]:
    """单文件解析（含模型降级链）。

    规则解析优先；图片按 model_chain 主→备逐个尝试 vision。
    """
    result = parse_file_rule_based(file_path)
    if result["method"] != "vision":
        return result
    # 图片：主→备模型链
    last_err = ""
    for model in model_chain or []:
        try:
            text = await _extract_image_text(file_path, model)
            if text and not text.startswith("[图片解析失败"):
                result["text"] = text
                result["model_used"] = getattr(model, "model_name", "")
                return result
            last_err = text
        except Exception as e:
            last_err = str(e)
    result["text"] = last_err or "[图片解析失败]"
    result["error"] = result["text"]
    return result
