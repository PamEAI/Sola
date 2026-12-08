import base64
import os
from pathlib import Path

from langchain_core.tools import tool
from langchain_core.messages import HumanMessage
from src.tools._model_resolver import get_chat_model_for_task
from src.tools.image_preprocessor import preprocess_image

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".gif", ".bmp", ".webp"}
_VISION_MODELS = ["MiniCPM-V:latest", "qwen3.5:4b", "qwen3.5:9b"]


async def _describe_with_model(model, file_path: str, question: str) -> str:
    image_url = preprocess_image(file_path)

    message = HumanMessage(
        content=[
            {"type": "text", "text": question},
            {"type": "image_url", "image_url": {"url": image_url}},
        ]
    )
    response = await model.ainvoke([message])
    return str(response.content)


@tool
async def image_understand(file_path: str, question: str = "描述这张图片的内容") -> dict:
    """理解图片内容，描述、问答、识别。支持 JPG/PNG/GIF/BMP/WebP。"""
    if not os.path.exists(file_path):
        return {"error": f"文件不存在: {file_path}"}

    if Path(file_path).suffix.lower() not in IMAGE_EXTENSIONS:
        return {"error": f"不是支持的图片格式: {file_path}"}

    model = await get_chat_model_for_task(
        task_type="image_understanding",
        fallback_names=_VISION_MODELS,
        temperature=0.3,
    )
    if not model:
        return {
            "file_path": file_path,
            "question": question,
            "error": "未找到可用的 image_understanding 视觉模型，请在模型路由中配置",
            "method": "vision_understand",
            "is_image": True,
        }

    try:
        description = await _describe_with_model(model, file_path, question)
        return {
            "file_path": file_path,
            "question": question,
            "description": description,
            "model": getattr(model, 'model_name', 'vision-model'),
            "method": "vision_understand",
            "is_image": True,
        }
    except Exception as e:
        return {
            "file_path": file_path,
            "question": question,
            "error": f"图片理解调用失败: {e}",
            "method": "vision_understand",
            "is_image": True,
        }
