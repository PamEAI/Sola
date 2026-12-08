"""File upload validation utilities."""

import os
from fastapi import HTTPException, UploadFile

from src.config import settings


# 允许上传的扩展名白名单（文档 / 图片 / 常见压缩包）
ALLOWED_EXTENSIONS = {
    # 文档
    "pdf", "doc", "docx", "xls", "xlsx", "ppt", "pptx",
    "txt", "md", "markdown", "csv", "json", "xml", "html", "htm",
    # 图片
    "png", "jpg", "jpeg", "gif", "bmp", "webp", "tiff", "tif",
    # 压缩包
    "zip", "rar", "7z", "tar", "gz",
}

# 明确禁止的可执行/脚本扩展名
FORBIDDEN_EXTENSIONS = {
    "exe", "bat", "cmd", "sh", "py", "pyw", "js", "vbs", "vba",
    "dll", "bin", "scr", "msi", "com", "pif", "apk", "ipa",
    "jar", "class", "so", "dylib",
}


def _get_extension(filename: str | None) -> str:
    """Return lowercase extension without dot."""
    if not filename:
        return ""
    ext = os.path.splitext(filename)[1]
    return ext.lower().strip(".")


def validate_upload_file(file: UploadFile) -> None:
    """Validate a single uploaded file for size and type.

    Raises HTTPException 413 for oversized files and 400 for disallowed types.
    """
    ext = _get_extension(file.filename)

    if ext in FORBIDDEN_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"禁止上传可执行或脚本文件: .{ext}",
        )

    if ext and ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"不支持的文件类型: .{ext}",
        )

    # FastAPI/Starlette does not expose content length reliably before reading,
    # so callers should read content and then call validate_upload_size.


def validate_upload_size(content: bytes) -> None:
    """Validate that uploaded content does not exceed the configured max size."""
    if len(content) > settings.max_file_size:
        raise HTTPException(
            status_code=413,
            detail=f"文件大小超过限制 {settings.max_file_size / (1024 * 1024):.0f}MB",
        )
