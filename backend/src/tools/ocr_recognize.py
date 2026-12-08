import base64
import os
from pathlib import Path

from langchain_core.tools import tool
from langchain_core.messages import HumanMessage
from src.tools._model_resolver import get_chat_model_for_task
from src.tools.image_preprocessor import preprocess_image

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp"}
_VISION_MODELS = ["MiniCPM-V:latest", "qwen3.5:4b", "qwen3.5:9b"]


async def _ocr_by_vision(file_path: str, language: str) -> str:
    """使用 vision 模型提取图片中的文字。"""
    image_url = preprocess_image(file_path)

    lang_hint = "中文和英文" if language == "ch" else language
    model = await get_chat_model_for_task(
        task_type="image_ocr",
        fallback_names=_VISION_MODELS,
        temperature=0.3,
    )
    if not model:
        return "[OCR 识别失败: 未找到可用的 image_ocr 视觉模型，请在模型路由中配置]"

    try:
        message = HumanMessage(
            content=[
                {
                    "type": "text",
                    "text": f"请识别这张图片中的所有文字，保持原有排版，直接输出识别结果。主要语言：{lang_hint}。",
                },
                {"type": "image_url", "image_url": {"url": image_url}},
            ]
        )
        response = await model.ainvoke([message])
        return str(response.content)
    except Exception as e:
        return f"[OCR 识别失败: {e}]"


@tool
async def ocr_recognize(file_path: str, language: str = "ch") -> dict:
    """对图片进行OCR文字识别，支持中文、英文、表格。"""
    if not os.path.exists(file_path):
        return {"error": f"文件不存在: {file_path}"}

    if Path(file_path).suffix.lower() not in IMAGE_EXTENSIONS:
        return {"error": f"不是支持的图片格式: {file_path}"}

    text = await _ocr_by_vision(file_path, language)
    return {
        "file_path": file_path,
        "language": language,
        "text": text,
        "method": "vision_ocr",
        "is_image": True,
    }
