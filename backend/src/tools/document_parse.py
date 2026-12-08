import base64
import os
from pathlib import Path
from typing import Optional
from langchain_core.tools import tool
from langchain_core.messages import HumanMessage
from src.tools._model_resolver import get_chat_model_for_task
from src.tools.image_preprocessor import preprocess_image

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp"}


def _is_image(file_path: str) -> bool:
    return Path(file_path).suffix.lower() in IMAGE_EXTENSIONS


def _extract_pdf_text(file_path: str) -> str:
    """使用 pymupdf 提取 PDF 文本。"""
    try:
        import fitz  # pymupdf
        doc = fitz.open(file_path)
        text_parts = []
        for page in doc:
            text_parts.append(page.get_text())
        doc.close()
        return "\n\n".join(text_parts)
    except Exception as e:
        return f"[PDF 解析失败: {e}]"


def _extract_docx_text(file_path: str) -> str:
    """使用 python-docx 提取 Word 文本。"""
    try:
        from docx import Document
        doc = Document(file_path)
        paragraphs = [p.text for p in doc.paragraphs if p.text.strip()]
        return "\n\n".join(paragraphs)
    except Exception as e:
        return f"[DOCX 解析失败: {e}]"


def _extract_docx_markdown(file_path: str) -> str:
    """使用 mammoth 将 Word 转换为 Markdown，保留标题、列表、表格等结构。"""
    try:
        import mammoth
        with open(file_path, "rb") as f:
            result = mammoth.convert_to_markdown(f)
            return result.value or "[DOCX 内容为空]"
    except Exception as e:
        return f"[DOCX Markdown 转换失败: {e}]"


def _extract_excel_markdown(file_path: str) -> str:
    """使用 pandas + tabulate 将 Excel 转换为 Markdown 表格。"""
    try:
        import pandas as pd
        xl = pd.ExcelFile(file_path)
        parts = []
        for sheet_name in xl.sheet_names:
            df = pd.read_excel(file_path, sheet_name=sheet_name)
            if df.empty:
                parts.append(f"## Sheet: {sheet_name}\n\n[空工作表]")
                continue
            # 填充合并单元格导致的 NaN（按列前向填充）
            df = df.ffill()
            md = df.to_markdown(index=False)
            parts.append(f"## Sheet: {sheet_name}\n\n{md}")
        return "\n\n".join(parts)
    except Exception as e:
        return f"[Excel Markdown 转换失败: {e}]"


# Vision-capable models to try for images, in order of preference
_VISION_MODELS = ["MiniCPM-V:latest", "qwen3.5:4b", "qwen3.5:9b"]


async def _extract_image_text(file_path: str) -> str:
    """使用 vision 模型提取图片中的文字和视觉信息。"""
    image_url = preprocess_image(file_path)

    model = await get_chat_model_for_task(
        task_type="image_understanding",
        fallback_names=_VISION_MODELS,
        temperature=0.3,
    )
    if not model:
        return "[图片解析失败: 未找到可用的 image_understanding 视觉模型，请在模型路由中配置]"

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


@tool
async def document_parse(file_path: str, enable_ocr: bool = True, enable_table: bool = True) -> dict:
    """解析PDF/Word/图片等文档，提取文本、表格、图片结构。"""
    if not os.path.exists(file_path):
        return {"error": f"文件不存在: {file_path}"}

    ext = Path(file_path).suffix.lower()

    if ext in IMAGE_EXTENSIONS:
        text = await _extract_image_text(file_path)
        return {
            "text": text,
            "fileType": ext.upper().replace(".", ""),
            "method": "vision",
            "is_image": True,
            "file_path": file_path,
        }
    elif ext == ".pdf":
        text = _extract_pdf_text(file_path)
        return {
            "text": text,
            "fileType": "PDF",
            "method": "pymupdf",
            "file_path": file_path,
        }
    elif ext == ".docx":
        text = _extract_docx_markdown(file_path)
        return {
            "text": text,
            "fileType": "WORD",
            "method": "mammoth-markdown",
            "file_path": file_path,
        }
    elif ext in (".xlsx", ".xls"):
        text = _extract_excel_markdown(file_path)
        return {
            "text": text,
            "fileType": "EXCEL",
            "method": "pandas-markdown",
            "file_path": file_path,
        }
    elif ext == ".doc":
        text = _extract_docx_text(file_path)
        return {
            "text": text,
            "fileType": "WORD",
            "method": "python-docx",
            "file_path": file_path,
        }
    else:
        # 其他格式，尝试作为文本读取
        try:
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                text = f.read()
            return {
                "text": text,
                "fileType": ext.upper().replace(".", ""),
                "method": "text",
                "file_path": file_path,
            }
        except Exception as e:
            return {
                "text": "",
                "fileType": ext.upper().replace(".", ""),
                "method": "unsupported",
                "error": str(e),
                "file_path": file_path,
            }
