"""
pdf_convert.py — PDF 格式转换工具集
PDF → Word（pdf2docx 保留排版）、PDF → Excel（tabula-py 提取表格）、
PDF → 图片（pymupdf 逐页渲染）、PDF → HTML、图片 → PDF。
依赖：pdf2docx、tabula-py（需系统 Java）、pymupdf、Pillow
"""

import json
import os
import uuid
from pathlib import Path
from typing import List, Optional

from src.config import settings


def pdf_convert(
    action: str,
    file_path: str = "",
    file_paths: Optional[List[str]] = None,
    pages: Optional[str] = None,
    output_format: str = "docx",
    dpi: int = 200,
    **kwargs,
) -> str:
    """
    PDF 格式转换工具集。

    Args:
        action: 操作类型 —
            "pdf_to_word": PDF 转 Word（保留排版、表格、图片）
            "pdf_to_excel": PDF 表格提取为 Excel
            "pdf_to_image": PDF 每页渲染为 PNG/JPG
            "pdf_to_html": PDF 转 HTML
            "image_to_pdf": 多张图片合并为 PDF
        file_path: 单个源文件路径
        file_paths: 多个文件路径（image_to_pdf 模式）
        pages: 页码范围，如 "1-3,5,7-10"，None 表示全部
        output_format: 图片输出格式（pdf_to_image 时为 "png" 或 "jpg"）
        dpi: 图片渲染分辨率（pdf_to_image 模式）

    Returns:
        转换结果文件路径与统计信息
    """
    exports_dir = settings.exports_dir
    os.makedirs(exports_dir, exist_ok=True)

    action_map = {
        "pdf_to_word": _pdf_to_word,
        "pdf_to_excel": _pdf_to_excel,
        "pdf_to_image": _pdf_to_image,
        "pdf_to_html": _pdf_to_html,
        "image_to_pdf": _image_to_pdf,
    }

    if action not in action_map:
        return json.dumps(
            {"error": f"未知操作: {action}，支持: {', '.join(action_map.keys())}"},
            ensure_ascii=False,
        )

    try:
        return action_map[action](
            file_path=file_path,
            file_paths=file_paths or [],
            pages=pages,
            output_format=output_format,
            dpi=dpi,
            exports_dir=exports_dir,
        )
    except Exception as e:
        return json.dumps({"error": f"转换失败: {e}"}, ensure_ascii=False)


def _parse_page_ranges(pages_str: str, total: int) -> list:
    """解析页码范围字符串 '1-3,5,7-10' → [0,1,2,4,6,7,8,9]（0-based）"""
    if not pages_str:
        return list(range(total))
    result = []
    for part in pages_str.split(","):
        part = part.strip()
        if "-" in part:
            start, end = part.split("-", 1)
            result.extend(range(int(start) - 1, min(int(end), total)))
        else:
            idx = int(part) - 1
            if 0 <= idx < total:
                result.append(idx)
    return sorted(set(result))


def _pdf_to_word(file_path, exports_dir, pages=None, **_):
    """PDF 转 Word（保留排版）"""
    from pdf2docx import Converter

    if not file_path or not os.path.exists(file_path):
        return json.dumps({"error": f"文件不存在: {file_path}"}, ensure_ascii=False)

    filename = f"pdf2docx_{uuid.uuid4().hex[:8]}.docx"
    output_path = os.path.join(exports_dir, filename)

    cv = Converter(file_path)
    try:
        if pages:
            page_list = _parse_page_ranges(pages, cv.page_count)
            if page_list:
                cv.convert(output_path, start=page_list[0], end=page_list[-1])
            else:
                cv.convert(output_path)
        else:
            cv.convert(output_path)
    finally:
        cv.close()

    return json.dumps(
        {
            "action": "pdf_to_word",
            "source": os.path.basename(file_path),
            "file_path": output_path,
            "pages_converted": pages or "all",
            "message": "PDF 已转换为 Word 文档",
        },
        ensure_ascii=False,
    )


def _pdf_to_excel(file_path, exports_dir, pages=None, **_):
    """PDF 表格提取为 Excel"""
    import tabula
    import pandas as pd

    if not file_path or not os.path.exists(file_path):
        return json.dumps({"error": f"文件不存在: {file_path}"}, ensure_ascii=False)

    tabula_pages = pages if pages else "all"
    dfs = tabula.read_pdf(
        file_path, pages=tabula_pages, multiple_tables=True,
        pandas_options={"header": 0},
    )

    if not dfs:
        return json.dumps(
            {"error": "未检测到任何表格。该 PDF 可能不包含表格或为扫描图片格式。"},
            ensure_ascii=False,
        )

    filename = f"pdf2excel_{uuid.uuid4().hex[:8]}.xlsx"
    output_path = os.path.join(exports_dir, filename)

    with pd.ExcelWriter(output_path, engine="openpyxl") as writer:
        for i, df in enumerate(dfs):
            sheet_name = f"表格{i + 1}" if len(dfs) > 1 else "Sheet1"
            df.to_excel(writer, sheet_name=sheet_name, index=False)

    total_rows = sum(len(df) for df in dfs)
    return json.dumps(
        {
            "action": "pdf_to_excel",
            "source": os.path.basename(file_path),
            "file_path": output_path,
            "tables_found": len(dfs),
            "total_rows": total_rows,
            "message": f"提取了 {len(dfs)} 个表格，共 {total_rows} 行数据",
        },
        ensure_ascii=False,
    )


def _pdf_to_image(file_path, exports_dir, dpi=200, output_format="png", pages=None, **_):
    """PDF 每页渲染为图片"""
    import pymupdf

    if not file_path or not os.path.exists(file_path):
        return json.dumps({"error": f"文件不存在: {file_path}"}, ensure_ascii=False)

    doc = pymupdf.open(file_path)
    total_pages = len(doc)
    page_indices = _parse_page_ranges(pages, total_pages) if pages else list(range(total_pages))

    output_dir = os.path.join(exports_dir, f"pdf2img_{uuid.uuid4().hex[:8]}")
    os.makedirs(output_dir, exist_ok=True)

    zoom = dpi / 72.0
    mat = pymupdf.Matrix(zoom, zoom)

    output_files = []
    for idx in page_indices:
        page = doc[idx]
        pix = page.get_pixmap(matrix=mat)
        ext = "jpg" if output_format == "jpg" else "png"
        img_name = f"page_{idx + 1}.{ext}"
        img_path = os.path.join(output_dir, img_name)
        if ext == "jpg":
            pix.save(img_path, jpg_quality=95)
        else:
            pix.save(img_path)
        output_files.append(img_path)

    doc.close()
    return json.dumps(
        {
            "action": "pdf_to_image",
            "source": os.path.basename(file_path),
            "output_directory": output_dir,
            "file_count": len(output_files),
            "format": output_format,
            "dpi": dpi,
            "files": output_files,
            "message": f"已将 {len(output_files)} 页转换为 {output_format.upper()}（{dpi} DPI）",
        },
        ensure_ascii=False,
    )


def _pdf_to_html(file_path, exports_dir, pages=None, **_):
    """PDF 转 HTML"""
    import pymupdf

    if not file_path or not os.path.exists(file_path):
        return json.dumps({"error": f"文件不存在: {file_path}"}, ensure_ascii=False)

    doc = pymupdf.open(file_path)
    total_pages = len(doc)
    page_indices = _parse_page_ranges(pages, total_pages) if pages else list(range(total_pages))

    html_parts = []
    for idx in page_indices:
        page = doc[idx]
        html_content = page.get_text("html")
        html_parts.append(
            f'<div class="page" id="page-{idx + 1}" '
            f'style="margin-bottom:32px;padding:16px;border:1px solid #e5e7eb;border-radius:8px;">'
            f'<h3 style="color:#6b7280;margin-bottom:8px;">第 {idx + 1} 页</h3>'
            f"{html_content}</div>"
        )
    doc.close()

    basename = os.path.basename(file_path)
    full_html = f"""<!DOCTYPE html>
<html lang="zh"><head><meta charset="UTF-8"><title>{basename}</title>
<style>
  body {{ font-family: "PingFang SC", "Microsoft YaHei", sans-serif; max-width: 960px;
         margin: 0 auto; padding: 24px; background: #f8fafc; color: #111827; }}
  h1 {{ font-size: 20px; color: #00B6A1; }}
  img {{ max-width: 100%; height: auto; }}
</style></head><body>
<h1>{basename} — HTML 预览</h1>
{"".join(html_parts)}
</body></html>"""

    filename = f"pdf2html_{uuid.uuid4().hex[:8]}.html"
    output_path = os.path.join(exports_dir, filename)
    Path(output_path).write_text(full_html, encoding="utf-8")

    return json.dumps(
        {
            "action": "pdf_to_html",
            "source": basename,
            "file_path": output_path,
            "pages_converted": len(page_indices),
            "message": f"PDF 已转换为 HTML（{len(page_indices)} 页）",
        },
        ensure_ascii=False,
    )


def _image_to_pdf(file_path, file_paths, exports_dir, **_):
    """多张图片合并为 PDF"""
    import pymupdf

    paths = [p for p in (file_paths or []) if os.path.exists(p)]
    if not paths and file_path and os.path.exists(file_path):
        paths = [file_path]

    if not paths:
        return json.dumps({"error": "未提供有效的图片文件"}, ensure_ascii=False)

    doc = pymupdf.open()
    for img_path in paths:
        img_doc = pymupdf.open(img_path)
        pdf_bytes = img_doc.convert_to_pdf()
        img_doc.close()
        img_pdf = pymupdf.open("pdf", pdf_bytes)
        doc.insert_pdf(img_pdf)
        img_pdf.close()

    filename = f"img2pdf_{uuid.uuid4().hex[:8]}.pdf"
    output_path = os.path.join(exports_dir, filename)
    doc.save(output_path)
    doc.close()

    return json.dumps(
        {
            "action": "image_to_pdf",
            "source_count": len(paths),
            "file_path": output_path,
            "message": f"已将 {len(paths)} 张图片合并为 PDF",
        },
        ensure_ascii=False,
    )
