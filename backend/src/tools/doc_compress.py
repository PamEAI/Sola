"""
doc_compress.py — 文档/图片压缩工具
PDF 压缩：降低内嵌图片质量、去除冗余数据
图片压缩：降低分辨率与质量（输出 JPEG）
依赖：pymupdf（PDF）、Pillow（图片）
"""

import json
import os
import uuid
from pathlib import Path

from src.config import settings


def doc_compress(
    file_path: str = "",
    quality: str = "medium",
    max_width: int = 0,
    **kwargs,
) -> str:
    """
    文档/图片压缩工具。

    Args:
        file_path: 源文件路径（支持 PDF、PNG、JPG、WEBP、BMP、TIFF）
        quality: 压缩级别 — "low"（最大压缩）/ "medium"（平衡）/ "high"（高质量）
        max_width: 图片最大宽度（像素），0 表示不缩放

    Returns:
        压缩后的文件路径与压缩比
    """
    if not file_path or not os.path.exists(file_path):
        return json.dumps({"error": f"文件不存在: {file_path}"}, ensure_ascii=False)

    exports_dir = settings.exports_dir
    os.makedirs(exports_dir, exist_ok=True)

    _, ext = os.path.splitext(file_path)
    ext = ext.lower()
    image_exts = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".tiff"}
    original_size = os.path.getsize(file_path)

    if ext == ".pdf":
        result = _compress_pdf(file_path, quality, exports_dir)
    elif ext in image_exts:
        result = _compress_image(file_path, quality, max_width, exports_dir)
    else:
        return json.dumps(
            {"error": f"不支持的格式: {ext}，支持: PDF、PNG、JPG、WEBP、BMP、TIFF"},
            ensure_ascii=False,
        )

    # 计算压缩比
    out_path = result.get("file_path", "")
    if out_path and os.path.exists(out_path):
        new_size = os.path.getsize(out_path)
        ratio = round((1 - new_size / original_size) * 100, 1) if original_size > 0 else 0
        result["original_size_kb"] = round(original_size / 1024, 1)
        result["compressed_size_kb"] = round(new_size / 1024, 1)
        result["compression_ratio"] = f"{ratio}%"
        result["message"] = f"压缩完成：{_fmt_size(original_size)} → {_fmt_size(new_size)}（减少 {ratio}%）"

    return json.dumps(result, ensure_ascii=False)


def _fmt_size(size_bytes: int) -> str:
    if size_bytes < 1024:
        return f"{size_bytes} B"
    elif size_bytes < 1024 * 1024:
        return f"{size_bytes / 1024:.1f} KB"
    else:
        return f"{size_bytes / 1024 / 1024:.1f} MB"


def _compress_pdf(file_path, quality, exports_dir):
    """PDF 压缩：重压缩内嵌图片 + deflate + garbage collection"""
    import pymupdf
    from PIL import Image
    import io

    quality_map = {
        "low": (40, 100),     # (JPEG 质量, 最大边长)
        "medium": (65, 150),
        "high": (85, 200),
    }
    jpeg_quality, max_side = quality_map.get(quality, quality_map["medium"])

    doc = pymupdf.open(file_path)

    for page in doc:
        img_list = page.get_images(full=True)
        for img_info in img_list:
            xref = img_info[0]
            try:
                base_image = doc.extract_image(xref)
                if not base_image:
                    continue

                pil_img = Image.open(io.BytesIO(base_image["image"]))

                # 超大图片缩放
                if max(pil_img.size) > max_side:
                    ratio = max_side / max(pil_img.size)
                    new_w = int(pil_img.width * ratio)
                    new_h = int(pil_img.height * ratio)
                    pil_img = pil_img.resize((new_w, new_h), Image.LANCZOS)

                if pil_img.mode in ("RGBA", "P"):
                    pil_img = pil_img.convert("RGB")

                buf = io.BytesIO()
                pil_img.save(buf, format="JPEG", quality=jpeg_quality, optimize=True)

                # 替换图片（通过 pymupdf 的 stream 方式）
                new_img = pymupdf.Pixmap(buf.getvalue())
                doc.replace_image(xref, pixmap=new_img)
            except Exception:
                continue

    filename = f"compressed_{uuid.uuid4().hex[:8]}.pdf"
    output_path = os.path.join(exports_dir, filename)
    doc.save(output_path, deflate=True, garbage=4)
    doc.close()

    return {"action": "compress_pdf", "file_path": output_path}


def _compress_image(file_path, quality, max_width, exports_dir):
    """图片压缩：降低分辨率与质量，输出 JPEG"""
    from PIL import Image

    quality_map = {"low": 40, "medium": 65, "high": 85}
    jpeg_quality = quality_map.get(quality, 65)

    img = Image.open(file_path)

    if max_width > 0 and img.width > max_width:
        ratio = max_width / img.width
        new_h = int(img.height * ratio)
        img = img.resize((max_width, new_h), Image.LANCZOS)

    if img.mode in ("RGBA", "P", "LA"):
        img = img.convert("RGB")

    filename = f"compressed_{uuid.uuid4().hex[:8]}.jpg"
    output_path = os.path.join(exports_dir, filename)
    img.save(output_path, format="JPEG", quality=jpeg_quality, optimize=True)

    return {"action": "compress_image", "file_path": output_path}
