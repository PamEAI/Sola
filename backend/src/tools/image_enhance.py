"""图片增强工具。

基于 Pillow + OpenCV + numpy 实现图片质量增强：
- 等比放大（LANCZOS 重采样）
- 锐化（UnsharpMask 反锐化掩模）
- 降噪（OpenCV fastNlMeansDenoisingColored 非局部均值降噪）
- 对比度增强（Pillow ImageEnhance.Contrast）

操作固定顺序：降噪 → 放大 → 对比度 → 锐化。
输出默认写入 settings.exports_dir（PNG 格式），函数返回 JSON 可序列化的 dict。

OpenCV（cv2）为可选依赖：存在时使用 fastNlMeansDenoisingColored 高质量降噪；
缺失时降级为 Pillow 中值滤波 + 高斯平滑组合降噪，并在返回值的 warnings 中说明。
"""

import logging
import uuid
from pathlib import Path
from typing import Any, Optional

import numpy as np
from PIL import Image, ImageEnhance, ImageFilter

from src.config import settings

logger = logging.getLogger(__name__)

# 支持的输入图片扩展名
SUPPORTED_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}

# 合法放大倍数范围，防止内存被异常参数耗尽
MAX_UPSCALE = 4.0
# 对比度系数合法范围
MIN_CONTRAST = 0.5
MAX_CONTRAST = 3.0


def image_enhance(
    file_path: str,
    output_path: Optional[str] = None,
    upscale: float = 1.0,
    sharpen: bool = False,
    denoise: bool = False,
    enhance_contrast: float = 1.0,
) -> dict[str, Any]:
    """对图片执行增强处理（降噪/放大/对比度/锐化）并保存结果。

    Args:
        file_path: 输入图片的绝对路径，支持 jpg/jpeg/png/webp/bmp。
        output_path: 输出文件绝对路径；为 None 时自动写入 exports 目录，
            文件名形如 ``enhanced_<uuid8>.png``。
        upscale: 等比放大倍数，1.0 表示不放大，最大 4.0。
        sharpen: 是否执行锐化（UnsharpMask）。
        denoise: 是否执行降噪（OpenCV 非局部均值彩色降噪，较慢）。
        enhance_contrast: 对比度系数，1.0 表示不调整。

    Returns:
        成功时返回 {"file_path", "original_size", "output_size", "operations"}；
        失败时返回 {"error": "中文错误描述"}。
    """
    src = Path(file_path)
    if not src.exists():
        return {"error": f"输入文件不存在: {file_path}"}
    if not src.is_file():
        return {"error": f"输入路径不是文件: {file_path}"}

    ext = src.suffix.lower()
    if ext not in SUPPORTED_EXTENSIONS:
        return {
            "error": f"不支持的图片格式 '{ext}'，仅支持: {', '.join(sorted(SUPPORTED_EXTENSIONS))}"
        }

    # 参数校验，避免异常参数导致内存耗尽或无效操作
    if upscale < 1.0 or upscale > MAX_UPSCALE:
        return {"error": f"upscale 需在 1.0 ~ {MAX_UPSCALE} 之间，当前值: {upscale}"}
    if enhance_contrast < MIN_CONTRAST or enhance_contrast > MAX_CONTRAST:
        return {
            "error": f"enhance_contrast 需在 {MIN_CONTRAST} ~ {MAX_CONTRAST} 之间，当前值: {enhance_contrast}"
        }

    try:
        # 统一转为 RGB，兼容 RGBA/灰度/调色板等模式，避免后续处理出现通道不一致
        image = Image.open(src).convert("RGB")
    except Exception as e:
        logger.warning("图片打开失败 %s: %s", file_path, e)
        return {"error": f"图片打开失败，文件可能已损坏: {str(e)}"}

    original_size = [image.width, image.height]
    operations: list[str] = []

    # 1. 降噪（优先 OpenCV 非局部均值降噪，cv2 缺失时降级为 Pillow 滤波组合）
    warnings: list[str] = []
    if denoise:
        try:
            import cv2  # 可选依赖，延迟导入避免无 OpenCV 环境下整个模块不可用

            arr = cv2.cvtColor(np.array(image), cv2.COLOR_RGB2BGR)
            arr = cv2.fastNlMeansDenoisingColored(arr, None, 10, 10, 7, 21)
            image = Image.fromarray(cv2.cvtColor(arr, cv2.COLOR_BGR2RGB))
            operations.append("denoise (cv2 fastNlMeans)")
        except ImportError:
            # 降级方案：中值滤波去椒盐噪点 + 轻度高斯平滑去高斯噪点
            image = image.filter(ImageFilter.MedianFilter(size=3))
            image = image.filter(ImageFilter.GaussianBlur(radius=1))
            operations.append("denoise (pillow fallback)")
            warnings.append("当前环境未安装 OpenCV，降噪已降级为 Pillow 滤波，效果弱于 fastNlMeansDenoisingColored")
        except Exception as e:
            logger.warning("降噪处理失败: %s", e)
            return {"error": f"降噪处理失败: {str(e)}"}

    # 2. 等比放大（LANCZOS 重采样，质量最高）
    if upscale > 1.0:
        new_w = max(1, round(image.width * upscale))
        new_h = max(1, round(image.height * upscale))
        image = image.resize((new_w, new_h), Image.LANCZOS)
        operations.append(f"upscale x{upscale}")

    # 3. 对比度增强
    if enhance_contrast != 1.0:
        image = ImageEnhance.Contrast(image).enhance(enhance_contrast)
        operations.append(f"contrast x{enhance_contrast}")

    # 4. 锐化（反锐化掩模：半径 2、强度 150%、阈值 3）
    if sharpen:
        image = image.filter(ImageFilter.UnsharpMask(radius=2, percent=150, threshold=3))
        operations.append("sharpen")

    # 确定输出路径：默认写入 exports 目录，文件名加 uuid 前缀防冲突
    if output_path:
        dst = Path(output_path)
    else:
        dst = Path(settings.exports_dir) / f"enhanced_{uuid.uuid4().hex[:8]}.png"
    try:
        dst.parent.mkdir(parents=True, exist_ok=True)
        # 输出格式由扩展名决定，无扩展名或非图片扩展名时默认 PNG
        save_ext = dst.suffix.lower()
        save_kwargs: dict[str, Any] = {}
        if save_ext in {".jpg", ".jpeg"}:
            save_kwargs["quality"] = 95
        image.save(dst, **save_kwargs)
    except Exception as e:
        logger.warning("图片保存失败 %s: %s", dst, e)
        return {"error": f"图片保存失败: {str(e)}"}

    if not operations:
        operations.append("copy（未指定增强操作，仅转存）")

    result: dict[str, Any] = {
        "file_path": str(dst.resolve()),
        "original_size": original_size,
        "output_size": [image.width, image.height],
        "operations": operations,
    }
    if warnings:
        result["warnings"] = warnings
    return result
