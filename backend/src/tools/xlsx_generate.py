"""XLSX 生成工具。

将 LLM 友好的 JSON 规格（spec）转换为带样式 / 公式 / 图表的 Excel 工作簿。
规格自文档化，单个 sheet 示例::

    {
      "title": "2025年销售汇总",                # 可选，写入工作簿核心属性 title
      "sheets": [
        {
          "name": "明细",                        # 可选，默认 Sheet{i}
          "headers": ["月份", "产品", "销量", "单价", "销售额"],
          "rows": [["1月", "A", 100, 59.9, null]],
          "formulas": [{"cell": "E2", "formula": "=C2*D2"}],
          "column_widths": {"A": 10, "B": 12},
          "freeze_header": true,
          "number_formats": {"D": "#,##0.00", "E": "#,##0.00"},
          "header_style": {"bold": true, "bg_color": "#4472C4", "font_color": "#FFFFFF"},
          "merges": ["A1:E1"],
          "chart": {"type": "bar", "title": "月销量", "x": "A", "y": "E"}
        }
      ]
    }

约定：
- headers 存在时固定写入第 1 行，数据从第 2 行开始；无 headers 时数据从第 1 行开始。
- chart.x / chart.y 使用列字母引用本 sheet 数据；y 可为单列字母或多列字母列表
  （bar/line 生成多系列；pie 仅取第一列并告警）。
- formulas 仅写入公式字符串，不在后端计算公式值（由 Excel/WPS 打开时计算）。
"""

import logging
import re
import uuid
from pathlib import Path
from typing import Any

from openpyxl import Workbook
from openpyxl.chart import BarChart, LineChart, PieChart, Reference
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import column_index_from_string, get_column_letter

from src.config import settings

logger = logging.getLogger(__name__)

# 支持的图表类型
_CHART_TYPES = {"bar", "line", "pie"}
# 单元格地址（如 E2）与合并区域（如 A1:E1）的宽松校验
_CELL_RE = re.compile(r"^[A-Za-z]{1,3}[1-9][0-9]*$")
_RANGE_RE = re.compile(r"^[A-Za-z]{1,3}[1-9][0-9]*:[A-Za-z]{1,3}[1-9][0-9]*$")
_HEX_COLOR_RE = re.compile(r"^[0-9A-Fa-f]{6}$")
# Excel sheet 名非法字符
_SHEET_NAME_BAD_CHARS_RE = re.compile(r"[\[\]:*?/\\]")


def _normalize_color(value: Any, field: str, warnings: list[str]) -> str | None:
    """把 '#4472C4' / '4472C4' 归一化为 openpyxl 需要的 6 位大写 hex；非法则告警并返回 None。"""
    if not isinstance(value, str):
        warnings.append(f"{field} 颜色值必须是字符串，已忽略: {value!r}")
        return None
    color = value.lstrip("#").upper()
    if not _HEX_COLOR_RE.match(color):
        warnings.append(f"{field} 颜色格式非法（需 #RRGGBB），已忽略: {value}")
        return None
    return color


def _sanitize_sheet_name(raw: Any, index: int, used: set[str], warnings: list[str]) -> str:
    """按 Excel 规则清洗 sheet 名（去非法字符、限长 31、去重）。"""
    name = str(raw).strip() if raw is not None else ""
    if not name:
        name = f"Sheet{index}"
    cleaned = _SHEET_NAME_BAD_CHARS_RE.sub("_", name)[:31]
    if cleaned != name:
        warnings.append(f"sheet 名 '{name}' 含非法字符或超长，已改为 '{cleaned}'")
    final = cleaned
    suffix = 2
    while final in used:
        final = f"{cleaned[:28]}_{suffix}"
        suffix += 1
    if final != cleaned:
        warnings.append(f"sheet 名 '{cleaned}' 重复，已改为 '{final}'")
    used.add(final)
    return final


def _col_index(letter: Any, ctx: str, warnings: list[str]) -> int | None:
    """列字母 → 列序号；非法输入告警并返回 None。"""
    if not isinstance(letter, str) or not letter.strip():
        warnings.append(f"{ctx} 的列字母非法，已忽略: {letter!r}")
        return None
    try:
        return column_index_from_string(letter.strip().upper())
    except ValueError:
        warnings.append(f"{ctx} 的列字母非法，已忽略: {letter}")
        return None


def _apply_header_style(ws, headers: list[Any], style: dict, warnings: list[str]) -> None:
    """应用表头样式：加粗 / 底色 / 字体颜色，并居中。"""
    if not isinstance(style, dict):
        warnings.append("header_style 必须是对象，已忽略")
        style = {}
    bold = bool(style.get("bold", True))  # 默认加粗
    font_color = _normalize_color(style.get("font_color"), "header_style.font_color", warnings) \
        if style.get("font_color") else None
    bg_color = _normalize_color(style.get("bg_color"), "header_style.bg_color", warnings) \
        if style.get("bg_color") else None
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.font = Font(bold=bold, color=font_color or "000000")
        if bg_color:
            cell.fill = PatternFill(start_color=bg_color, end_color=bg_color, fill_type="solid")
        cell.alignment = Alignment(horizontal="center", vertical="center")


def _add_chart(ws, chart_spec: dict, ncols: int, data_start: int, data_end: int,
               has_headers: bool, warnings: list[str]) -> bool:
    """按 chart 规格向 sheet 添加一个图表，数据引用本 sheet 列字母范围。返回是否添加成功。"""
    chart_type = chart_spec.get("type")
    if chart_type not in _CHART_TYPES:
        raise ValueError(
            f"图表类型 '{chart_type}' 不支持，仅支持: {', '.join(sorted(_CHART_TYPES))}"
        )
    if data_end < data_start:
        warnings.append(f"sheet '{ws.title}' 无数据行，已跳过图表")
        return False

    x_idx = _col_index(chart_spec.get("x"), f"sheet '{ws.title}' chart.x", warnings)
    if x_idx is None:
        return False
    # y 支持单列字母或多列字母列表
    y_raw = chart_spec.get("y")
    y_letters = y_raw if isinstance(y_raw, list) else [y_raw]
    y_indices: list[int] = []
    for letter in y_letters:
        idx = _col_index(letter, f"sheet '{ws.title}' chart.y", warnings)
        if idx is not None:
            y_indices.append(idx)
    if not y_indices:
        warnings.append(f"sheet '{ws.title}' chart.y 无有效列，已跳过图表")
        return False
    # 列超出实际数据范围时告警并跳过图表（避免引用空列）
    for idx in [x_idx, *y_indices]:
        if idx > ncols:
            warnings.append(
                f"sheet '{ws.title}' 图表引用的列 {get_column_letter(idx)} 超出数据范围，已跳过图表"
            )
            return False
    if chart_type == "pie" and len(y_indices) > 1:
        warnings.append(f"sheet '{ws.title}' 饼图仅支持单列数值，已取第一列")
        y_indices = y_indices[:1]

    chart = {"bar": BarChart, "line": LineChart, "pie": PieChart}[chart_type]()
    chart.title = chart_spec.get("title") or ws.title

    cats = Reference(ws, min_col=x_idx, min_row=data_start, max_row=data_end)
    for y_idx in y_indices:
        if has_headers:
            # 含表头：min_row=1 配合 titles_from_data 让系列名取表头文字
            values = Reference(ws, min_col=y_idx, min_row=1, max_row=data_end)
            chart.add_data(values, titles_from_data=True)
        else:
            values = Reference(ws, min_col=y_idx, min_row=data_start, max_row=data_end)
            chart.add_data(values, titles_from_data=False)
    chart.set_categories(cats)

    # 图表锚点放在数据区右侧空列，避免遮挡数据
    anchor = f"{get_column_letter(ncols + 2)}2"
    ws.add_chart(chart, anchor)
    return True


def xlsx_generate(spec: dict, output_filename: str = None) -> dict:
    """根据 JSON 规格生成 XLSX 文件。

    Args:
        spec: 工作簿规格字典，见模块 docstring；必须包含非空 sheets 列表。
        output_filename: 输出文件名（不含目录），缺省时自动生成 uuid 文件名。

    Returns:
        成功: {"file_path": 绝对路径, "sheets": N, "rows_total": N, "charts": N, "warnings": [...]}
        失败: {"error": "中文错误描述"}
    """
    warnings: list[str] = []

    # ---- 入参校验 ----
    if not isinstance(spec, dict):
        return {"error": "spec 必须是 JSON 对象（dict）"}
    sheets_spec = spec.get("sheets")
    if not isinstance(sheets_spec, list) or not sheets_spec:
        return {"error": "spec.sheets 不能为空，至少需要一个 sheet 定义"}

    try:
        wb = Workbook()
        # 移除 openpyxl 默认创建的 Sheet，统一按 spec 重建
        wb.remove(wb.active)
        if spec.get("title"):
            wb.properties.title = str(spec["title"])

        used_names: set[str] = set()
        rows_total = 0
        charts_total = 0

        for i, sheet_spec in enumerate(sheets_spec, start=1):
            if not isinstance(sheet_spec, dict):
                return {"error": f"第 {i} 个 sheet 定义必须是 JSON 对象"}
            name = _sanitize_sheet_name(sheet_spec.get("name"), i, used_names, warnings)
            ws = wb.create_sheet(title=name)

            headers = sheet_spec.get("headers")
            if headers is not None and not isinstance(headers, list):
                warnings.append(f"sheet '{name}' 的 headers 必须是数组，已忽略")
                headers = None
            has_headers = bool(headers)

            # ---- 表头 ----
            if has_headers:
                for col_idx, header in enumerate(headers, start=1):
                    ws.cell(row=1, column=col_idx, value=header)
                _apply_header_style(ws, headers, sheet_spec.get("header_style") or {}, warnings)

            data_start = 2 if has_headers else 1
            ncols = len(headers) if has_headers else 0

            # ---- 数据行（长度与 headers 不一致时截断 / 补 None 并告警）----
            rows = sheet_spec.get("rows") or []
            if not isinstance(rows, list):
                return {"error": f"sheet '{name}' 的 rows 必须是数组"}
            ncols_from_rows = 0
            for r, row in enumerate(rows):
                if not isinstance(row, list):
                    warnings.append(f"sheet '{name}' 第 {r + 1} 行数据不是数组，已跳过")
                    continue
                ncols_from_rows = max(ncols_from_rows, len(row))
                if has_headers and len(row) != len(headers):
                    warnings.append(
                        f"sheet '{name}' 第 {r + 1} 行长度 {len(row)} 与表头 {len(headers)} 不一致，"
                        "已截断或补空"
                    )
                    row = (row + [None] * len(headers))[: len(headers)]
                for c, value in enumerate(row, start=1):
                    ws.cell(row=data_start + r, column=c, value=value)
                rows_total += 1
            ncols = max(ncols, ncols_from_rows)
            data_end = data_start + len(rows) - 1

            # ---- 数字格式（按列字母应用到数据区）----
            number_formats = sheet_spec.get("number_formats") or {}
            if isinstance(number_formats, dict):
                for letter, fmt in number_formats.items():
                    idx = _col_index(letter, f"sheet '{name}' number_formats", warnings)
                    if idx is None or not isinstance(fmt, str):
                        if not isinstance(fmt, str):
                            warnings.append(f"sheet '{name}' 列 {letter} 的 number_format 非法，已忽略")
                        continue
                    for r in range(data_start, data_end + 1):
                        ws.cell(row=r, column=idx).number_format = fmt
            else:
                warnings.append(f"sheet '{name}' 的 number_formats 必须是对象，已忽略")

            # ---- 列宽 ----
            column_widths = sheet_spec.get("column_widths") or {}
            if isinstance(column_widths, dict):
                for letter, width in column_widths.items():
                    idx = _col_index(letter, f"sheet '{name}' column_widths", warnings)
                    if idx is None or not isinstance(width, (int, float)) or width <= 0:
                        if idx is not None:
                            warnings.append(f"sheet '{name}' 列 {letter} 的宽度非法，已忽略")
                        continue
                    ws.column_dimensions[get_column_letter(idx)].width = width
            else:
                warnings.append(f"sheet '{name}' 的 column_widths 必须是对象，已忽略")

            # ---- 显式公式（只写入字符串，不计算）----
            formulas = sheet_spec.get("formulas") or []
            if isinstance(formulas, list):
                for item in formulas:
                    if not isinstance(item, dict) or not item.get("cell") or not item.get("formula"):
                        warnings.append(f"sheet '{name}' 存在非法 formula 项（需含 cell 与 formula），已忽略")
                        continue
                    cell_addr = str(item["cell"]).strip().upper()
                    if not _CELL_RE.match(cell_addr):
                        warnings.append(f"sheet '{name}' 公式目标单元格非法，已忽略: {item['cell']}")
                        continue
                    formula = str(item["formula"]).strip()
                    if not formula.startswith("="):
                        formula = "=" + formula
                        warnings.append(f"sheet '{name}' 单元格 {cell_addr} 公式缺少 '='，已自动补全")
                    ws[cell_addr] = formula
            else:
                warnings.append(f"sheet '{name}' 的 formulas 必须是数组，已忽略")

            # ---- 合并单元格 ----
            merges = sheet_spec.get("merges") or []
            if isinstance(merges, list):
                for rng in merges:
                    if not isinstance(rng, str) or not _RANGE_RE.match(rng.strip()):
                        warnings.append(f"sheet '{name}' 合并区域非法，已忽略: {rng!r}")
                        continue
                    ws.merge_cells(rng.strip().upper())
            else:
                warnings.append(f"sheet '{name}' 的 merges 必须是数组，已忽略")

            # ---- 冻结首行 ----
            if sheet_spec.get("freeze_header"):
                ws.freeze_panes = "A2" if has_headers else "A1"

            # ---- 图表（chart.type 非法直接报错，其余问题降级为告警）----
            chart_spec = sheet_spec.get("chart")
            if chart_spec is not None:
                if not isinstance(chart_spec, dict):
                    warnings.append(f"sheet '{name}' 的 chart 必须是对象，已忽略")
                elif _add_chart(ws, chart_spec, ncols, data_start, data_end, has_headers, warnings):
                    charts_total += 1

        if not wb.sheetnames:
            return {"error": "未生成任何 sheet"}

        # ---- 落盘到 exports 目录 ----
        exports_dir = Path(settings.exports_dir).resolve()
        exports_dir.mkdir(parents=True, exist_ok=True)
        prefix = uuid.uuid4().hex[:8]
        if output_filename:
            safe_name = Path(str(output_filename)).name  # 仅取文件名，防止目录逃逸
            if not safe_name.lower().endswith(".xlsx"):
                safe_name += ".xlsx"
            safe_name = f"{prefix}_{safe_name}"
        else:
            safe_name = f"xlsx_{prefix}.xlsx"
        final_path = exports_dir / safe_name
        wb.save(str(final_path))

        logger.info(
            "xlsx_generate 成功: %s（%d 个 sheet，%d 行数据，%d 个图表）",
            final_path, len(wb.sheetnames), rows_total, charts_total,
        )
        return {
            "file_path": str(final_path),
            "sheets": len(wb.sheetnames),
            "rows_total": rows_total,
            "charts": charts_total,
            "warnings": warnings,
        }
    except ValueError as e:
        # 图表类型非法等显式校验错误
        logger.warning("xlsx_generate 校验失败: %s", e)
        return {"error": str(e)}
    except Exception as e:
        logger.exception("xlsx_generate 执行异常")
        return {"error": f"XLSX 生成失败: {e}"}
