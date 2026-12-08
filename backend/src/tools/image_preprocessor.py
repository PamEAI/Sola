"""统一图片预处理模块。

为所有 vision 工具提供压缩、格式转换、对比度增强、锐化等预处理能力，
降低 token 消耗并提升多模态模型识别准确率。
"""

import base64
import io
import logging
from pathlib import Path
from typing import Any, Union

from PIL import Image, ImageEnhance, ImageFilter

logger = logging.getLogger(__name__)

DEFAULT_CONFIG: dict[str, Any] = {
    "max_size": 2048,
    "quality": 85,
    "enhance_contrast": 1.0,
    "sharpen": False,
    "output_format": "JPEG",
}


def preprocess_image(
    image_input: Union[str, bytes, Path],
    config: dict[str, Any] | None = None,
) -> str:
    """统一预处理图片，返回 data:image/jpeg;base64,... 格式字符串。

    支持输入文件路径、base64 字符串（可带/不带 data URI 前缀）或 bytes。
    任何预处理步骤失败时都会回退到原图编码，避免阻断后续 vision 调用。
    """
    cfg = {**DEFAULT_CONFIG, **(config or {})}

    try:
        img_bytes = _load_image_bytes(image_input)
        img = Image.open(io.BytesIO(img_bytes))
    except Exception as e:
        logger.warning(f"图片预处理加载失败，尝试原图回退: {e}")
        return _fallback_data_uri(image_input)

    try:
        # 统一转成 RGB，去除透明通道并兼容 JPEG
        if img.mode in ("RGBA", "LA", "P"):
            img = img.convert("RGB")
        elif img.mode != "RGB":
            img = img.convert("RGB")

        # 等比缩放，控制长边不超过 max_size
        max_size = int(cfg.get("max_size", 2048))
        if max_size > 0 and max(img.size) > max_size:
            ratio = max_size / max(img.size)
            new_size = (int(img.width * ratio), int(img.height * ratio))
            img = img.resize(new_size, Image.Resampling.LANCZOS)

        # 对比度增强
        contrast_factor = float(cfg.get("enhance_contrast", 1.0))
        if contrast_factor > 0 and abs(contrast_factor - 1.0) > 1e-6:
            enhancer = ImageEnhance.Contrast(img)
            img = enhancer.enhance(contrast_factor)

        # 锐化
        if cfg.get("sharpen", False):
            img = img.filter(ImageFilter.SHARPEN)

        # 编码输出
        output_format = str(cfg.get("output_format", "JPEG")).upper()
        quality = int(cfg.get("quality", 85))
        buffer = io.BytesIO()

        if output_format == "PNG":
            img.save(buffer, format="PNG", optimize=True)
            mime = "image/png"
        else:
            # 默认 JPEG，体积小且兼容性最好
            img.save(buffer, format="JPEG", quality=quality, optimize=True)
            mime = "image/jpeg"

        encoded = base64.b64encode(buffer.getvalue()).decode("utf-8")
        return f"data:{mime};base64,{encoded}"

    except Exception as e:
        logger.warning(f"图片预处理过程失败，尝试原图回退: {e}")
        return _fallback_data_uri(image_input)


def _load_image_bytes(image_input: Union[str, bytes, Path]) -> bytes:
    """从多种输入格式加载图片 bytes。"""
    if isinstance(image_input, (str, Path)):
        path = Path(image_input)
        if path.exists():
            with open(path, "rb") as f:
                return f.read()
        # 不存在则按 base64 字符串处理
        return _decode_base64(str(image_input))

    if isinstance(image_input, bytes):
        return image_input

    raise ValueError(f"不支持的图片输入类型: {type(image_input)}")


def _decode_base64(data: str) -> bytes:
    """解码 base64 字符串，支持 data URI 前缀。"""
    if data.startswith("data:"):
        parts = data.split(",", 1)
        if len(parts) < 2:
            raise ValueError("非法的 data URI 格式")
        data = parts[1]
    return base64.b64decode(data)


def _fallback_data_uri(image_input: Union[str, bytes, Path]) -> str:
    """预处理失败时的兜底：尽量返回 JPEG data URI。"""
    try:
        img_bytes = _load_image_bytes(image_input)
        try:
            img = Image.open(io.BytesIO(img_bytes))
            if img.mode in ("RGBA", "LA", "P"):
                img = img.convert("RGB")
            buffer = io.BytesIO()
            img.save(buffer, format="JPEG", quality=85, optimize=True)
            encoded = base64.b64encode(buffer.getvalue()).decode("utf-8")
            return f"data:image/jpeg;base64,{encoded}"
        except Exception:
            # 连 PIL 都打不开，直接原样 base64 编码按 JPEG 声明
            encoded = base64.b64encode(img_bytes).decode("utf-8")
            return f"data:image/jpeg;base64,{encoded}"
    except Exception as e:
        logger.error(f"图片预处理兜底也失败: {e}")
        raise
