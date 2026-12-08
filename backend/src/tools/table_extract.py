"""
table_extract.py — 表格识别提取工具
从 PDF 或图片中自动检测并提取表格，输出为 JSON / Excel / Markdown。
文本型 PDF 优先使用 tabula-py；图片型先转 PDF 再提取。
依赖：tabula-py（需系统 Java）、openpyxl、Pillow、pymupdf
"""

import json
import os
import uuid
from typing import Optional

from src.config import settings


def table_extract(
    file_path: str,
    output_format: str = "json",
    pages: Optional[str] = None,
    **kwargs,
) -> str:
    """
    从文档中提取表格。

    Args:
        file_path: 文件路径（支持 PDF、PNG、JPG、WEBP、BMP）
        output_format: 输出格式 —
            "json": 结构化 JSON（行列数据）
            "excel": Excel 文件
            "markdown": Markdown 表格
        pages: PDF 页码范围（如 "1-3,5"），None 表示全部

    Returns:
        提取的表格数据与统计
    """
    if not file_path or not os.path.exists(file_path):
        return json.dumps({"error": f"文件不存在: {file_path}"}, ensure_ascii=False)

    _, ext = os.path.splitext(file_path)
    ext = ext.lower()

    if ext == ".pdf":
        return _extract_from_pdf(file_path, output_format, pages)
    elif ext in {".png", ".jpg", ".jpeg", ".webp", ".bmp"}:
        return _extract_from_image(file_path, output_format)
    else:
        return json.dumps(
            {"error": f"不支持的格式: {ext}，支持: PDF、PNG、JPG、WEBP"},
            ensure_ascii=False,
        )


def _extract_from_pdf(file_path, output_format, pages):
    """从 PDF 提取表格"""
    import tabula
    import pandas as pd

    tabula_pages = pages if pages else "all"

    try:
        dfs = tabula.read_pdf(
            file_path, pages=tabula_pages, multiple_tables=True,
            pandas_options={"header": 0}, silent=True,
        )
    except Exception as e:
        return json.dumps({"error": f"表格提取失败: {e}"}, ensure_ascii=False)

    if not dfs:
        try:
            dfs = tabula.read_pdf(
                file_path, pages=tabula_pages, multiple_tables=True,
                header=None, silent=True,
            )
        except Exception:
            pass

    if not dfs:
        return json.dumps(
            {
                "tables": [],
                "message": "未检测到表格。该 PDF 可能是扫描件（图片型），建议先 OCR 再提取。",
            },
            ensure_ascii=False,
        )

    return _format_output(dfs, output_format, file_path)


def _extract_from_image(file_path, output_format):
    """从图片提取表格：图片 → 单页 PDF → tabula 提取"""
    import pymupdf
    from PIL import Image
    import io

    img = Image.open(file_path)
    if img.mode == "RGBA":
        img = img.convert("RGB")

    buf = io.BytesIO()
    img.save(buf, format="PDF")
    buf.seek(0)

    tmp_pdf = pymupdf.open("pdf", buf.read())
    tmp_dir = settings.temp_dir
    os.makedirs(tmp_dir, exist_ok=True)
    tmp_path = os.path.join(tmp_dir, f"tmp_{uuid.uuid4().hex[:8]}.pdf")
    tmp_pdf.save(tmp_path)
    tmp_pdf.close()

    try:
        result = _extract_from_pdf(tmp_path, output_format, pages=None)
    finally:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)

    return result


def _format_output(dfs, output_format, source_path):
    """将 DataFrame 列表格式化为目标格式"""
    import pandas as pd

    tables = []
    for i, df in enumerate(dfs):
        df = df.dropna(how="all").dropna(axis=1, how="all").fillna("")
        headers = [str(c) for c in df.columns.tolist()]
        rows = [[str(v) for v in row] for row in df.values.tolist()]
        tables.append({
            "table_index": i + 1,
            "headers": headers,
            "rows": rows,
            "row_count": len(rows),
        })

    total_rows = sum(t["row_count"] for t in tables)

    if output_format == "excel":
        return _to_excel(dfs, source_path, tables, total_rows)
    elif output_format == "markdown":
        return _to_markdown(tables, total_rows)
    else:
        return json.dumps(
            {
                "source": os.path.basename(source_path),
                "tables": tables,
                "table_count": len(tables),
                "total_rows": total_rows,
                "message": f"提取了 {len(tables)} 个表格，共 {total_rows} 行数据",
            },
            ensure_ascii=False,
        )


def _to_excel(dfs, source_path, tables, total_rows):
    """导出为 Excel"""
    import pandas as pd

    exports_dir = settings.exports_dir
    os.makedirs(exports_dir, exist_ok=True)
    filename = f"table_extract_{uuid.uuid4().hex[:8]}.xlsx"
    output_path = os.path.join(exports_dir, filename)

    with pd.ExcelWriter(output_path, engine="openpyxl") as writer:
        for i, df in enumerate(dfs):
            sheet = f"表格{i + 1}" if len(dfs) > 1 else "Sheet1"
            df.to_excel(writer, sheet_name=sheet, index=False)

    return json.dumps(
        {
            "source": os.path.basename(source_path),
            "file_path": output_path,
            "table_count": len(tables),
            "total_rows": total_rows,
            "message": f"已提取 {len(tables)} 个表格到 Excel，共 {total_rows} 行",
        },
        ensure_ascii=False,
    )


def _to_markdown(tables, total_rows):
    """导出为 Markdown"""
    md_parts = []
    for t in tables:
        lines = [
            "| " + " | ".join(t["headers"]) + " |",
            "| " + " | ".join(["---"] * len(t["headers"])) + " |",
        ]
        for row in t["rows"]:
            lines.append("| " + " | ".join(row) + " |")
        md_parts.append(f"### 表格 {t['table_index']}\n\n" + "\n".join(lines))

    return json.dumps(
        {
            "format": "markdown",
            "table_count": len(tables),
            "total_rows": total_rows,
            "content": "\n\n".join(md_parts),
            "message": f"提取了 {len(tables)} 个表格，共 {total_rows} 行",
        },
        ensure_ascii=False,
    )
