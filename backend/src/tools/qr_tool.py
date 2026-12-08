"""
qr_tool.py — 二维码/条形码生成与识别工具
生成：文本/URL → PNG 二维码（支持标准/圆角/圆形三种样式）
识别：图片 → 二维码内容列表
依赖：qrcode[pil]（生成）、pyzbar + libzbar（识别）
"""

import base64
import io
import json
import os
import uuid

from src.config import settings

try:
    import qrcode
    from qrcode.image.styledpil import StyledPilImage
    from qrcode.image.styles.moduledrawers import (
        RoundedModuleDrawer,
        CircleModuleDrawer,
    )

    HAS_QRCODE = True
except ImportError:
    HAS_QRCODE = False

try:
    from pyzbar.pyzbar import decode as zbar_decode
    from PIL import Image

    HAS_ZBAR = True
except ImportError:
    HAS_ZBAR = False


def qr_tool(
    action: str = "generate",
    content: str = "",
    image_path: str = "",
    style: str = "default",
    size: int = 10,
    border: int = 4,
    fill_color: str = "#000000",
    back_color: str = "#FFFFFF",
    **kwargs,
) -> str:
    """
    二维码/条形码工具。

    Args:
        action: 操作类型 — "generate"（生成）或 "scan"（识别）
        content: 生成时的文本/URL 内容
        image_path: 扫描时的图片路径
        style: 二维码样式 — "default"（标准方块）、"rounded"（圆角）、"circle"（圆形）
        size: 每个模块的像素大小（默认 10）
        border: 边框宽度（默认 4）
        fill_color: 前景色（十六进制，如 "#000000"）
        back_color: 背景色（十六进制，如 "#FFFFFF"）

    Returns:
        生成模式：文件路径与 Base64 缩略
        识别模式：识别到的内容列表
    """
    if action == "generate":
        return _generate_qr(content, style, size, border, fill_color, back_color)
    elif action == "scan":
        return _scan_qr(image_path)
    else:
        return json.dumps(
            {"error": f"未知操作: {action}，支持 generate / scan"}, ensure_ascii=False
        )


def _generate_qr(content, style, size, border, fill_color, back_color):
    if not HAS_QRCODE:
        return json.dumps(
            {"error": "qrcode 库未安装，请执行: pip install qrcode[pil]"},
            ensure_ascii=False,
        )
    if not content:
        return json.dumps({"error": "content 不能为空"}, ensure_ascii=False)

    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_H,
        box_size=size,
        border=border,
    )
    qr.add_data(content)
    qr.make(fit=True)

    if style == "rounded":
        img = qr.make_image(
            image_factory=StyledPilImage,
            module_drawer=RoundedModuleDrawer(),
            fill_color=fill_color,
            back_color=back_color,
        )
    elif style == "circle":
        img = qr.make_image(
            image_factory=StyledPilImage,
            module_drawer=CircleModuleDrawer(),
            fill_color=fill_color,
            back_color=back_color,
        )
    else:
        img = qr.make_image(fill_color=fill_color, back_color=back_color)

    exports_dir = settings.exports_dir
    os.makedirs(exports_dir, exist_ok=True)
    filename = f"qr_{uuid.uuid4().hex[:8]}.png"
    file_path = os.path.join(exports_dir, filename)
    img.save(file_path)

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    b64 = base64.b64encode(buf.getvalue()).decode()

    return json.dumps(
        {
            "action": "generate",
            "content": content,
            "file_path": file_path,
            "preview_base64": f"data:image/png;base64,{b64}",
            "style": style,
        },
        ensure_ascii=False,
    )


def _scan_qr(image_path):
    if not HAS_ZBAR:
        return json.dumps(
            {
                "error": "pyzbar 库未安装，请执行: pip install pyzbar；"
                "Linux 另需 apt install libzbar0"
            },
            ensure_ascii=False,
        )
    if not image_path or not os.path.exists(image_path):
        return json.dumps({"error": f"图片不存在: {image_path}"}, ensure_ascii=False)

    img = Image.open(image_path)
    results = zbar_decode(img)

    if not results:
        return json.dumps(
            {
                "action": "scan",
                "results": [],
                "message": "未识别到任何二维码或条形码",
            },
            ensure_ascii=False,
        )

    items = []
    for obj in results:
        items.append(
            {
                "type": obj.type,
                "data": obj.data.decode("utf-8", errors="replace"),
                "quality": obj.quality,
            }
        )

    return json.dumps(
        {
            "action": "scan",
            "image_path": image_path,
            "count": len(items),
            "results": items,
        },
        ensure_ascii=False,
    )
