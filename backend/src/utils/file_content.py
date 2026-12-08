import os
import base64
from pathlib import Path
from typing import Optional

from langchain_core.messages import HumanMessage
from sqlalchemy.ext.asyncio import AsyncSession

from src.models.router import ModelRouter

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp"}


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


async def _describe_image(file_path: str, db: AsyncSession) -> str:
    """使用 vision 模型生成图片描述。"""
    try:
        router = ModelRouter(db)
        model = await router.get_chat_model("image_understanding")

        with open(file_path, "rb") as f:
            image_data = base64.b64encode(f.read()).decode("utf-8")

        ext = Path(file_path).suffix.lower().replace(".", "")
        if ext == "jpg":
            ext = "jpeg"

        message = HumanMessage(
            content=[
                {"type": "text", "text": "请详细描述这张图片的内容，包括文字和视觉信息。"},
                {"type": "image_url", "image_url": {"url": f"data:image/{ext};base64,{image_data}"}},
            ]
        )
        response = await model.ainvoke([message])
        return str(response.content)
    except Exception as e:
        return f"[图片理解失败: {e}]"


async def read_file_content(file_path: str, db: AsyncSession) -> str:
    """读取文件内容并转为文本。

    - 文档（PDF/DOCX/TXT等）直接提取文本
    - 图片使用 vision 模型生成描述
    - 其他格式尝试作为文本读取
    """
    if not os.path.exists(file_path):
        return f"[文件不存在: {file_path}]"

    ext = Path(file_path).suffix.lower()

    if ext in IMAGE_EXTENSIONS:
        return await _describe_image(file_path, db)
    elif ext == ".pdf":
        return _extract_pdf_text(file_path)
    elif ext in (".docx", ".doc"):
        return _extract_docx_text(file_path)
    else:
        try:
            with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
                return f.read()
        except Exception as e:
            return f"[文件读取失败: {e}]"
