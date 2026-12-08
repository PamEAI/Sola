"""PDF 工具集。

提供 PDF 表单读写、页面操作（合并/拆分/旋转/裁剪）、元数据读写，
以及 Markdown 转 PDF（markdown2 → HTML → WeasyPrint 渲染，Pango 自动处理
中文字体；WeasyPrint 不可用时回退 xhtml2pdf，标准脚注转上标引用）能力。

所有函数均为普通同步函数，供 agent_tools executor 以 ``func(**params)`` 调用；
返回值为 JSON 可序列化 dict，出错时返回 ``{"error": "中文错误描述"}``。
生成的输出文件统一写入 ``settings.exports_dir``，文件名带 uuid 前缀防冲突。
"""

import html
import logging
import os
import re
import subprocess
import uuid
from pathlib import Path
from typing import Any, Optional

import pikepdf

from src.config import settings

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# 通用辅助
# ---------------------------------------------------------------------------

def _check_pdf_file(file_path: str) -> tuple[Optional[Path], Optional[dict]]:
    """校验 PDF 输入文件存在且为 .pdf，返回 (Path, None) 或 (None, 错误 dict)。"""
    if not file_path:
        return None, {"error": "缺少必填参数 file_path"}
    path = Path(file_path)
    if not path.exists():
        return None, {"error": f"文件不存在: {file_path}"}
    if not path.is_file():
        return None, {"error": f"路径不是文件: {file_path}"}
    if path.suffix.lower() != ".pdf":
        return None, {"error": f"不是 PDF 文件: {file_path}"}
    return path, None


def _make_output_path(suffix: str, output_path: Optional[str] = None,
                      stem: str = "output") -> Path:
    """生成输出文件路径：未指定时写入 exports_dir 并加 uuid 前缀。

    output_path 仅接受位于 settings.exports_dir 内的路径（防止模型/调用方把
    产物写到可下载目录之外导致前端无下载链接）；越界时回退默认路径并告警。
    """
    exports = Path(settings.exports_dir).resolve()
    exports.mkdir(parents=True, exist_ok=True)
    default_out = exports / f"{uuid.uuid4().hex[:8]}_{stem}{suffix}"
    if output_path:
        out = Path(output_path).resolve()
        try:
            out.relative_to(exports)
        except ValueError:
            logger.warning(
                f"output_path 越界（不在 {exports} 内），已回退默认路径: {output_path}"
            )
            return default_out
        out.parent.mkdir(parents=True, exist_ok=True)
        return out
    return default_out


def _parse_pages(pages_str: Optional[str], total: int) -> list[int]:
    """解析页码范围字符串（形如 "1-3,5"，1-based），返回 0-based 有序索引列表。

    pages_str 为空或 None 时表示全部页。非法片段直接跳过并记 warning。
    """
    if not pages_str:
        return list(range(total))

    result: list[int] = []
    for part in str(pages_str).split(","):
        part = part.strip()
        if not part:
            continue
        try:
            if "-" in part:
                start_s, end_s = part.split("-", 1)
                start = int(start_s) - 1
                end = int(end_s)
                result.extend(range(max(start, 0), min(end, total)))
            else:
                idx = int(part) - 1
                if 0 <= idx < total:
                    result.append(idx)
        except ValueError:
            logger.warning(f"忽略非法页码片段: {part!r}")
    return sorted(set(result))


# ---------------------------------------------------------------------------
# 表单字段操作
# ---------------------------------------------------------------------------

def _get_field_type(field) -> str:
    """获取表单字段类型。"""
    ft = str(field.get("/FT", ""))
    if ft == "/Tx":
        return "text"
    elif ft == "/Btn":
        ff = int(field.get("/Ff", 0))
        if ff & (1 << 15):  # Radio 标志位
            return "radio"
        return "checkbox"
    elif ft == "/Ch":
        ff = int(field.get("/Ff", 0))
        if ff & (1 << 17):  # Combo 标志位
            return "dropdown"
        return "listbox"
    elif ft == "/Sig":
        return "signature"
    return "unknown"


def _get_field_options(field, field_type: str) -> dict:
    """获取字段附加选项（checkbox 状态值 / 下拉与列表选项 / 单选选项）。"""
    options: dict[str, Any] = {}

    if field_type == "checkbox":
        ap = field.get("/AP")
        if ap and "/N" in ap:
            states = [str(k) for k in ap["/N"].keys()]
            options["states"] = states
            options["checked_value"] = next(
                (s for s in states if s != "/Off"), states[0] if states else None
            )
    elif field_type in ("dropdown", "listbox"):
        opt = field.get("/Opt")
        if opt:
            opts = []
            for item in opt:
                # /Opt 数组项可能是字符串，也可能是 [导出值, 显示文本] 二元数组
                if isinstance(item, (list, pikepdf.Array)) and len(item) >= 2:
                    opts.append({"value": str(item[0]), "label": str(item[1])})
                else:
                    opts.append({"value": str(item), "label": str(item)})
            options["options"] = opts
    elif field_type == "radio":
        kids = field.get("/Kids")
        if kids:
            radio_opts = []
            for kid in kids:
                ap = kid.get("/AP")
                if ap and "/N" in ap:
                    states = [str(k) for k in ap["/N"].keys() if str(k) != "/Off"]
                    if states:
                        radio_opts.append(states[0])
            options["options"] = radio_opts

    return options


def _collect_fields(pdf: pikepdf.Pdf) -> list[dict]:
    """递归收集 PDF 中全部表单字段信息。"""
    fields: list[dict] = []

    if "/AcroForm" not in pdf.Root:
        return fields
    acroform = pdf.Root.AcroForm
    if "/Fields" not in acroform:
        return fields

    def process_field(field, parent_name: str = ""):
        name = str(field.get("/T", ""))
        full_name = f"{parent_name}.{name}" if parent_name else name

        kids = field.get("/Kids")
        if kids:
            has_named_kids = any("/T" in kid for kid in kids)
            if has_named_kids:
                for kid in kids:
                    process_field(kid, full_name)
                return

        field_type = _get_field_type(field)
        if field_type == "unknown":
            return

        field_info: dict[str, Any] = {"id": full_name, "type": field_type}

        value = field.get("/V")
        if value is not None:
            field_info["current_value"] = str(value)

        field_info.update(_get_field_options(field, field_type))

        # 通过 /P 引用定位所在页码
        page_ref = field.get("/P")
        if page_ref is not None:
            try:
                for i, page in enumerate(pdf.pages):
                    if page.objgen == page_ref.objgen:
                        field_info["page"] = i + 1
                        break
            except Exception:
                pass

        fields.append(field_info)

    for field in acroform.Fields:
        process_field(field)

    return fields


def pdf_form_info(file_path: str) -> dict:
    """列出 PDF 表单字段（字段名、类型、当前值、可选值等）。

    Args:
        file_path: PDF 文件绝对路径。

    Returns:
        {"has_fields": bool, "count": int, "fields": [...]}
    """
    path, err = _check_pdf_file(file_path)
    if err:
        return err

    try:
        with pikepdf.open(path) as pdf:
            fields = _collect_fields(pdf)
    except Exception as e:
        logger.warning(f"打开 PDF 失败: {e}")
        return {"error": f"无法打开 PDF: {e}"}

    if not fields:
        return {
            "has_fields": False,
            "count": 0,
            "fields": [],
            "hint": "该 PDF 没有可填写的表单字段",
        }
    return {"has_fields": True, "count": len(fields), "fields": fields}


def pdf_form_fill(file_path: str, data: dict, output_path: Optional[str] = None) -> dict:
    """填充 PDF 表单并输出新 PDF。

    Args:
        file_path: 源 PDF 文件绝对路径。
        data: 字段值映射，形如 {"字段名": "值"}；checkbox 支持 true/false 布尔简写。
        output_path: 输出 PDF 路径，缺省时写入 exports_dir。

    Returns:
        {"file_path": str, "fields_filled": int, "fields_requested": int}
    """
    path, err = _check_pdf_file(file_path)
    if err:
        return err
    if not isinstance(data, dict) or not data:
        return {"error": "参数 data 必须是非空字典，形如 {\"字段名\": \"值\"}"}

    try:
        pdf = pikepdf.open(path)
    except Exception as e:
        logger.warning(f"打开 PDF 失败: {e}")
        return {"error": f"无法打开 PDF: {e}"}

    try:
        if "/AcroForm" not in pdf.Root or "/Fields" not in pdf.Root.AcroForm:
            return {"error": "该 PDF 没有表单字段"}

        acroform = pdf.Root.AcroForm
        existing_fields = {f["id"]: f for f in _collect_fields(pdf)}

        # 校验输入数据
        errors: list[str] = []
        for field_id, value in data.items():
            if field_id not in existing_fields:
                errors.append(f"字段不存在: {field_id}")
                continue
            field_info = existing_fields[field_id]
            field_type = field_info["type"]

            if field_type == "checkbox" and "states" in field_info:
                valid_states = field_info["states"]
                bool_values = ("true", "True", "false", "False", "1", "0")
                sval = str(value)
                if (sval not in valid_states and f"/{sval}" not in valid_states
                        and sval not in bool_values):
                    errors.append(
                        f"字段 {field_id} 取值非法，可选: {valid_states} 或 true/false"
                    )
            if field_type in ("dropdown", "listbox") and "options" in field_info:
                valid_values = [opt["value"] for opt in field_info["options"]]
                if str(value) not in valid_values:
                    errors.append(f"字段 {field_id} 取值非法，可选: {valid_values}")

        if errors:
            return {"error": "字段校验失败: " + "; ".join(errors)}

        # 执行填充
        filled_count = 0

        def fill_field(field, parent_name: str = ""):
            nonlocal filled_count
            name = str(field.get("/T", ""))
            full_name = f"{parent_name}.{name}" if parent_name else name

            kids = field.get("/Kids")
            if kids:
                has_named_kids = any("/T" in kid for kid in kids)
                if has_named_kids:
                    for kid in kids:
                        fill_field(kid, full_name)
                    return

            if full_name not in data:
                return

            value = data[full_name]
            field_type = _get_field_type(field)

            if field_type == "checkbox":
                # checkbox 需要同时设置 /V 与 /AS
                if str(value) in ("true", "True", "1") or value is True:
                    ap = field.get("/AP")
                    checked = "/Yes"
                    if ap and "/N" in ap:
                        checked = next(
                            (str(k) for k in ap["/N"].keys() if str(k) != "/Off"), "/Yes"
                        )
                    name_val = checked if checked.startswith("/") else f"/{checked}"
                    field["/V"] = pikepdf.Name(name_val)
                    field["/AS"] = pikepdf.Name(name_val)
                else:
                    field["/V"] = pikepdf.Name("/Off")
                    field["/AS"] = pikepdf.Name("/Off")
            else:
                field["/V"] = pikepdf.String(str(value))

            filled_count += 1

        for field in acroform.Fields:
            fill_field(field)

        # 标记查看器重新生成外观
        if "/NeedAppearances" not in acroform:
            acroform["/NeedAppearances"] = True

        out = _make_output_path(".pdf", output_path, stem=f"{path.stem}_filled")
        pdf.save(str(out))
    except Exception as e:
        logger.warning(f"表单填充失败: {e}")
        return {"error": f"表单填充失败: {e}"}
    finally:
        try:
            pdf.close()
        except Exception:
            pass

    return {
        "file_path": str(out),
        "fields_filled": filled_count,
        "fields_requested": len(data),
    }


# ---------------------------------------------------------------------------
# 页面操作
# ---------------------------------------------------------------------------

def pdf_pages_merge(file_paths: list, output_path: Optional[str] = None) -> dict:
    """合并多个 PDF 为一个文件。

    Args:
        file_paths: 待合并的 PDF 路径列表（按顺序合并）。
        output_path: 输出 PDF 路径，缺省时写入 exports_dir。

    Returns:
        {"file_path": str, "total_pages": int, "sources": [str]}
    """
    if not isinstance(file_paths, (list, tuple)) or len(file_paths) < 2:
        return {"error": "参数 file_paths 至少需要 2 个 PDF 路径"}

    paths: list[Path] = []
    for p in file_paths:
        path, err = _check_pdf_file(str(p))
        if err:
            return err
        paths.append(path)

    out = _make_output_path(".pdf", output_path, stem="merged")
    opened: list[pikepdf.Pdf] = []
    try:
        output_pdf = pikepdf.new()
        sources: list[str] = []
        for path in paths:
            src = pikepdf.open(path)
            opened.append(src)
            page_count = len(src.pages)
            sources.append(f"{path.name} ({page_count} 页)")
            for page in src.pages:
                output_pdf.pages.append(page)

        total_pages = len(output_pdf.pages)
        output_pdf.save(str(out))
        output_pdf.close()
    except Exception as e:
        logger.warning(f"PDF 合并失败: {e}")
        return {"error": f"PDF 合并失败: {e}"}
    finally:
        for src in opened:
            try:
                src.close()
            except Exception:
                pass

    return {"file_path": str(out), "total_pages": total_pages, "sources": sources}


def pdf_pages_split(file_path: str, output_dir: Optional[str] = None) -> dict:
    """拆分 PDF 为单页文件。

    Args:
        file_path: 源 PDF 文件绝对路径。
        output_dir: 输出目录，缺省时在 exports_dir 下新建 uuid 子目录。

    Returns:
        {"output_dir": str, "total_pages": int, "files": [str]}
    """
    path, err = _check_pdf_file(file_path)
    if err:
        return err

    if output_dir:
        out_dir = Path(output_dir).resolve()
    else:
        out_dir = Path(settings.exports_dir).resolve() / uuid.uuid4().hex[:8]
    out_dir.mkdir(parents=True, exist_ok=True)

    try:
        pdf = pikepdf.open(path)
    except Exception as e:
        logger.warning(f"打开 PDF 失败: {e}")
        return {"error": f"无法打开 PDF: {e}"}

    stem = path.stem
    outputs: list[str] = []
    try:
        for i, page in enumerate(pdf.pages, 1):
            out_path = out_dir / f"{stem}_page{i:03d}.pdf"
            single = pikepdf.new()
            single.pages.append(page)
            single.save(str(out_path))
            single.close()
            outputs.append(str(out_path))
        pdf.close()
    except Exception as e:
        logger.warning(f"PDF 拆分失败: {e}")
        return {"error": f"PDF 拆分失败: {e}"}

    return {"output_dir": str(out_dir), "total_pages": len(outputs), "files": outputs}


def pdf_pages_rotate(file_path: str, degrees: int, pages: Optional[str] = None,
                     output_path: Optional[str] = None) -> dict:
    """旋转 PDF 指定页面。

    Args:
        file_path: 源 PDF 文件绝对路径。
        degrees: 旋转角度，仅支持 90 / 180 / 270（顺时针，叠加在原有角度上）。
        pages: 页码范围（形如 "1-3,5"，1-based），缺省为全部页。
        output_path: 输出 PDF 路径，缺省时写入 exports_dir。

    Returns:
        {"file_path": str, "degrees": int, "pages_rotated": int}
    """
    path, err = _check_pdf_file(file_path)
    if err:
        return err
    if degrees not in (90, 180, 270):
        return {"error": "旋转角度 degrees 必须是 90、180 或 270"}

    try:
        pdf = pikepdf.open(path)
    except Exception as e:
        logger.warning(f"打开 PDF 失败: {e}")
        return {"error": f"无法打开 PDF: {e}"}

    try:
        page_indices = _parse_pages(pages, len(pdf.pages))
        if not page_indices:
            return {"error": f"页码范围 {pages!r} 没有命中任何页面（共 {len(pdf.pages)} 页）"}

        for idx in page_indices:
            page = pdf.pages[idx]
            current = int(page.get("/Rotate", 0))
            page["/Rotate"] = (current + degrees) % 360

        out = _make_output_path(".pdf", output_path, stem=f"{path.stem}_rotated")
        pdf.save(str(out))
        pdf.close()
    except Exception as e:
        logger.warning(f"PDF 旋转失败: {e}")
        return {"error": f"PDF 旋转失败: {e}"}

    return {"file_path": str(out), "degrees": degrees, "pages_rotated": len(page_indices)}


def pdf_pages_crop(file_path: str, box: str, pages: Optional[str] = None,
                   output_path: Optional[str] = None) -> dict:
    """裁剪 PDF 指定页面（同时设置 mediabox 与 cropbox）。

    Args:
        file_path: 源 PDF 文件绝对路径。
        box: 裁剪框，格式 "left,bottom,right,top"，单位 pt，例如 "50,50,550,750"。
        pages: 页码范围（形如 "1-3,5"，1-based），缺省为全部页。
        output_path: 输出 PDF 路径，缺省时写入 exports_dir。

    Returns:
        {"file_path": str, "box": {...}, "pages_cropped": int}
    """
    path, err = _check_pdf_file(file_path)
    if err:
        return err

    try:
        parts = [float(x.strip()) for x in str(box).split(",")]
        if len(parts) != 4:
            raise ValueError
        left, bottom, right, top = parts
        if right <= left or top <= bottom:
            return {"error": "裁剪框非法：需满足 right > left 且 top > bottom"}
    except (ValueError, TypeError):
        return {"error": '裁剪框格式非法，应为 "left,bottom,right,top"，例如 "50,50,550,750"'}

    try:
        pdf = pikepdf.open(path)
    except Exception as e:
        logger.warning(f"打开 PDF 失败: {e}")
        return {"error": f"无法打开 PDF: {e}"}

    try:
        page_indices = _parse_pages(pages, len(pdf.pages))
        if not page_indices:
            return {"error": f"页码范围 {pages!r} 没有命中任何页面（共 {len(pdf.pages)} 页）"}

        for idx in page_indices:
            page = pdf.pages[idx]
            page.mediabox = pikepdf.Array([left, bottom, right, top])
            page.cropbox = pikepdf.Array([left, bottom, right, top])

        out = _make_output_path(".pdf", output_path, stem=f"{path.stem}_cropped")
        pdf.save(str(out))
        pdf.close()
    except Exception as e:
        logger.warning(f"PDF 裁剪失败: {e}")
        return {"error": f"PDF 裁剪失败: {e}"}

    return {
        "file_path": str(out),
        "box": {"left": left, "bottom": bottom, "right": right, "top": top},
        "pages_cropped": len(page_indices),
    }


# ---------------------------------------------------------------------------
# 元数据操作
# ---------------------------------------------------------------------------

# 允许写入的元数据字段及其 XMP 命名空间映射
_META_ALLOWED_KEYS = {"Title", "Author", "Subject", "Keywords", "Creator", "Producer"}
_META_XMP_MAP = {
    "Title": "dc:title",
    "Author": "dc:creator",
    "Subject": "dc:description",
    "Keywords": "pdf:Keywords",
    "Creator": "xmp:CreatorTool",
    "Producer": "pdf:Producer",
}


def pdf_meta_get(file_path: str) -> dict:
    """读取 PDF 元数据与基本信息。

    Args:
        file_path: PDF 文件绝对路径。

    Returns:
        {"pages": int, "pdf_version": str, "page_size": {...},
         "metadata": {...}, "encrypted": bool, "has_form": bool, "has_outlines": bool}
    """
    path, err = _check_pdf_file(file_path)
    if err:
        return err

    try:
        with pikepdf.open(path) as pdf:
            info: dict[str, Any] = {
                "pages": len(pdf.pages),
                "pdf_version": str(pdf.pdf_version),
            }

            # 首页尺寸（pt）
            if len(pdf.pages) > 0:
                mbox = pdf.pages[0].mediabox
                info["page_size"] = {
                    "width": float(mbox[2] - mbox[0]),
                    "height": float(mbox[3] - mbox[1]),
                    "unit": "pt",
                }

            metadata: dict[str, str] = {}
            if pdf.docinfo:
                for key in pdf.docinfo.keys():
                    try:
                        metadata[str(key).lstrip("/")] = str(pdf.docinfo[key])
                    except Exception:
                        pass
            info["metadata"] = metadata
            info["encrypted"] = pdf.is_encrypted
            info["has_form"] = "/AcroForm" in pdf.Root
            info["has_outlines"] = "/Outlines" in pdf.Root
    except Exception as e:
        logger.warning(f"打开 PDF 失败: {e}")
        return {"error": f"无法打开 PDF: {e}"}

    return info


def pdf_meta_set(file_path: str, data: dict, output_path: Optional[str] = None) -> dict:
    """写入 PDF 元数据（XMP 与 docinfo 双写，兼容旧查看器）。

    Args:
        file_path: 源 PDF 文件绝对路径。
        data: 元数据字典，支持 Title / Author / Subject / Keywords / Creator / Producer
              （不区分大小写，其他键忽略）。
        output_path: 输出 PDF 路径，缺省时写入 exports_dir。

    Returns:
        {"file_path": str, "updated_fields": [str]}
    """
    path, err = _check_pdf_file(file_path)
    if err:
        return err
    if not isinstance(data, dict) or not data:
        return {"error": "参数 data 必须是非空字典"}

    try:
        pdf = pikepdf.open(path)
    except Exception as e:
        logger.warning(f"打开 PDF 失败: {e}")
        return {"error": f"无法打开 PDF: {e}"}

    try:
        updated: list[str] = []

        # 1) XMP 元数据（失败不致命，继续 docinfo）
        try:
            with pdf.open_metadata() as meta:
                for key, value in data.items():
                    normalized = str(key).title()
                    if normalized in _META_XMP_MAP:
                        try:
                            meta[_META_XMP_MAP[normalized]] = str(value)
                            updated.append(normalized)
                        except Exception:
                            pass
        except Exception as e:
            logger.warning(f"XMP 元数据写入失败（继续写 docinfo）: {e}")

        # 2) docinfo 兼容写入
        if not pdf.docinfo:
            pdf.docinfo = pikepdf.Dictionary()
        for key, value in data.items():
            normalized = str(key).title()
            if normalized in _META_ALLOWED_KEYS:
                pdf.docinfo[pikepdf.Name(f"/{normalized}")] = pikepdf.String(str(value))
                if normalized not in updated:
                    updated.append(normalized)

        if not updated:
            return {"error": f"没有可写入的元数据字段，仅支持: {sorted(_META_ALLOWED_KEYS)}"}

        # 更新修改时间
        from datetime import datetime
        now = datetime.now().strftime("D:%Y%m%d%H%M%S")
        pdf.docinfo[pikepdf.Name("/ModDate")] = pikepdf.String(now)

        out = _make_output_path(".pdf", output_path, stem=f"{path.stem}_meta")
        pdf.save(str(out))
        pdf.close()
    except Exception as e:
        logger.warning(f"元数据写入失败: {e}")
        return {"error": f"元数据写入失败: {e}"}

    return {"file_path": str(out), "updated_fields": updated}


# ---------------------------------------------------------------------------
# Markdown → PDF
# ---------------------------------------------------------------------------

_MD_EXTRAS = [
    "tables", "fenced-code-blocks", "header-ids", "strike",
    "cuddled-lists", "code-friendly",
]

# CJK 字体候选路径（xhtml2pdf 对 .ttf 支持最稳，.ttc 作为备选）。
# 覆盖：Linux 容器常见路径（Noto Sans CJK / WenQuanYi / AR PL / Droid）、
# Windows 字体目录、macOS 系统字体。
_CJK_FONT_CANDIDATES = [
    # Linux（Debian/Ubuntu fonts-noto-cjk 包）
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/noto/NotoSansCJK-Regular.ttc",
    # Linux（WenQuanYi）
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/usr/share/fonts/wqy-zenhei/wqy-zenhei.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
    # Linux（AR PL / Droid）
    "/usr/share/fonts/truetype/arphic/uming.ttc",
    "/usr/share/fonts/truetype/arphic/ukai.ttc",
    "/usr/share/fonts/droid/DroidSansFallbackFull.ttf",
    # Alpine 等精简镜像常见路径
    "/usr/share/fonts/noto/NotoSansCJKsc-Regular.otf",
    # Windows
    "C:\\Windows\\Fonts\\msyh.ttc",
    "C:\\Windows\\Fonts\\simhei.ttf",
    "C:\\Windows\\Fonts\\simsun.ttc",
    # macOS
    "/Library/Fonts/Arial Unicode.ttf",
    "/System/Library/Fonts/STHeiti Light.ttc",
    "/System/Library/Fonts/Hiragino Sans GB.ttc",
    "/System/Library/Fonts/PingFang.ttc",
]

# fc-list 不可用时，在字体目录下按文件名关键字递归兜底搜索
_CJK_FONT_SEARCH_DIRS = ["/usr/share/fonts", "/usr/local/share/fonts"]
_CJK_FONT_NAME_KEYWORDS = ("notosanscjk", "notoserifcjk", "wqy", "uming", "ukai",
                           "droidsansfallback", "sourcehansans", "sourcehanserif")


def _is_glyf_font(font_path: str) -> bool:
    """检查字体是否含 TrueType（glyf）轮廓——reportlab 仅支持该格式。

    .ttc 集合检查第一个子字体；CFF（PostScript）轮廓的字体（如 Debian
    fonts-noto-cjk 的 NotoSansCJK）返回 False。检测失败（无法解析）时返回
    True，交由后续流程处理并告警。
    """
    try:
        from fontTools.ttLib import TTFont as FTFont

        ft = FTFont(font_path, fontNumber=0, lazy=True)
        try:
            return "glyf" in ft
        finally:
            ft.close()
    except Exception:
        return True


def _find_cjk_font(explicit: Optional[str] = None) -> str:
    """定位可用的 CJK 字体文件。

    顺序：显式参数 → 环境变量 KIMI_CJK_FONT → 候选路径列表 →
    fc-list（Linux fontconfig）→ 字体目录关键字递归搜索。找不到返回空串。
    候选路径与 fc-list 结果会跳过 CFF 轮廓字体（reportlab 无法注册）。
    """
    for cand in (explicit, os.environ.get("KIMI_CJK_FONT")):
        if cand and Path(cand).exists():
            return str(cand)

    for cand in _CJK_FONT_CANDIDATES:
        if Path(cand).exists() and _is_glyf_font(cand):
            return cand

    # fc-list（Linux/macOS fontconfig）：优先 .ttf，其次 .ttc
    try:
        out = subprocess.run(
            ["fc-list", ":lang=zh", "file"],
            capture_output=True, text=True, timeout=10,
        ).stdout
        fpaths = [ln.split(":", 1)[0].strip() for ln in out.splitlines() if ln.strip()]
        ttf = [p for p in fpaths if p.lower().endswith(".ttf") and Path(p).exists() and _is_glyf_font(p)]
        if ttf:
            return ttf[0]
        ttc = [p for p in fpaths if p.lower().endswith((".ttc", ".otf")) and Path(p).exists() and _is_glyf_font(p)]
        if ttc:
            return ttc[0]
    except Exception:
        pass

    # 兜底：递归搜索常见字体目录（容器内未装 fontconfig 时）
    for search_dir in _CJK_FONT_SEARCH_DIRS:
        root = Path(search_dir)
        if not root.is_dir():
            continue
        try:
            for f in root.rglob("*"):
                if f.suffix.lower() not in (".ttf", ".ttc", ".otf"):
                    continue
                name = f.name.lower().replace("-", "").replace("_", "").replace(" ", "")
                if any(kw in name for kw in _CJK_FONT_NAME_KEYWORDS):
                    return str(f)
        except Exception:
            pass

    return ""


def _prepare_cjk_font(font_path: str) -> tuple[str, Optional[str]]:
    """把 CJK 字体处理成 reportlab/xhtml2pdf 可直接加载的 .ttf。

    reportlab 的 TTFont 不支持 .ttc（TrueType Collection），
    这里用 fontTools 提取集合中第一个子字体，转存为临时 .ttf；
    .otf（CFF 轮廓）reportlab 同样不支持，直接放弃并返回告警。

    Returns:
        (可用字体路径, 告警信息或 None)；无法处理时返回 ("", 告警)。
    """
    if not font_path:
        return "", None

    suffix = Path(font_path).suffix.lower()
    if suffix == ".ttf":
        return font_path, None

    if suffix == ".otf":
        return "", f"检测到 CJK 字体 {font_path} 为 OTF(CFF) 格式，reportlab 不支持，中文可能无法渲染"

    # .ttc：提取第一个子字体转存为 .ttf（按源文件+mtime 缓存，避免重复提取）
    try:
        from fontTools.ttLib import TTFont as FTFont

        temp_dir = Path(settings.temp_dir).resolve()
        temp_dir.mkdir(parents=True, exist_ok=True)
        cache_key = f"{font_path}:{Path(font_path).stat().st_mtime}"
        cache_name = f"cjk_{uuid.uuid5(uuid.NAMESPACE_URL, cache_key).hex[:12]}.ttf"
        cached = temp_dir / cache_name
        if not cached.exists():
            ft = FTFont(font_path, fontNumber=0)
            ft.save(str(cached))
            ft.close()
        logger.info(f"TTC 字体已提取子字体: {font_path} -> {cached}")
        return str(cached), None
    except Exception as e:
        logger.warning(f"TTC 字体提取失败: {e}")
        return "", f"CJK 字体 {font_path} 为 TTC 集合且子字体提取失败（{e}），中文可能无法渲染"


def _register_cjk_font(font_path: str) -> str:
    """把 .ttf 字体注册进 reportlab 与 xhtml2pdf 字体表，返回字体名。

    xhtml2pdf 的 @font-face file:// 加载在 Windows 上不可靠，这里改为：
    1. ``pdfmetrics.registerFont(TTFont(...))`` 注册 TrueType 字体；
    2. ``addMapping`` 把 bold/italic 变体都映射到同一字体；
    3. 写入 ``xhtml2pdf.default.DEFAULT_FONT``，使 CSS font-family 能解析到它。

    Returns:
        注册成功的字体名（如 "SolaCJK"）；失败返回空串。
    """
    try:
        from reportlab.lib.fonts import addMapping
        from reportlab.pdfbase import pdfmetrics
        from reportlab.pdfbase.ttfonts import TTFont
        from xhtml2pdf import default as x2p_default

        name = "SolaCJK"
        if name not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont(name, font_path))
            for bold in (0, 1):
                for italic in (0, 1):
                    addMapping(name, bold, italic, name)
        x2p_default.DEFAULT_FONT[name.lower()] = name
        return name
    except Exception as e:
        logger.warning(f"CJK 字体注册失败: {e}")
        return ""


def _build_pdf_css(font_name: str) -> str:
    """构建 xhtml2pdf 的 CSS：页面设置、CJK 字体、标题、表格、代码、引用列表。

    Args:
        font_name: 已通过 ``_register_cjk_font`` 注册的字体名；为空则用系统默认字体。
    """
    body_family = f'"{font_name}", sans-serif' if font_name else "sans-serif"
    # 注册了 CJK 字体时代码块也用它，保证代码注释中的中文不出现豆腐块
    code_family = f'"{font_name}", monospace' if font_name else "monospace"
    return f"""
@page {{ size: A4; margin: 2.2cm 2cm; }}
body {{ font-family: {body_family}; font-size: 11pt; line-height: 1.55; color: #1a1a1a; }}
h1 {{ font-size: 20pt; margin: 0 0 12pt; }}
h2 {{ font-size: 15pt; margin: 16pt 0 8pt; border-bottom: 1px solid #ccc; padding-bottom: 3pt; }}
h3 {{ font-size: 12.5pt; margin: 12pt 0 6pt; }}
p {{ margin: 0 0 8pt; text-align: justify; }}
a {{ color: #1a5fb4; text-decoration: none; }}
sup.cite a {{ color: #1a5fb4; }}
table {{ border-collapse: collapse; margin: 8pt 0; width: 100%; }}
th, td {{ border: 1px solid #999; padding: 4pt 6pt; font-size: 10pt; }}
th {{ background: #f0f0f0; }}
pre {{ background: #f6f8fa; border: 1px solid #e1e4e8; padding: 8pt; font-size: 9.5pt; font-family: {code_family}; }}
code {{ font-family: {code_family}; font-size: 9.5pt; }}
h2#references {{ margin-top: 20pt; }}
ol.references {{ font-size: 9.5pt; line-height: 1.4; }}
ol.references li {{ margin-bottom: 4pt; }}
""".strip()


# --- WeasyPrint 渲染（优先）:CSS 完整支持，排版接近浏览器预览 ---
# WeasyPrint 基于 Pango，中文字体（Noto Sans CJK / 微软雅黑 / 苹方）开箱即用，
# 无需像 xhtml2pdf 那样手动注册 TTFont。以下 CSS 参考 update/md2pdf 与
# WeasyPrint 官方示例，完整覆盖 margin/padding/line-height/border-radius 等。
_WPDF_CSS = """
@page { size: A4; margin: 2.2cm 2cm; }
body {
    font-family: 'Noto Sans CJK SC', 'Noto Sans SC', 'PingFang SC',
                 'Microsoft YaHei', 'WenQuanYi Zen Hei', sans-serif;
    font-size: 11pt; line-height: 1.6; color: #1a1a1a;
}
h1 { font-size: 20pt; margin: 0 0 12pt; }
h2 { font-size: 15pt; margin: 16pt 0 8pt; border-bottom: 1px solid #ccc; padding-bottom: 3pt; }
h3 { font-size: 12.5pt; margin: 12pt 0 6pt; }
h4 { font-size: 11.5pt; margin: 10pt 0 5pt; }
p { margin: 0 0 8pt; text-align: justify; }
a { color: #1a5fb4; text-decoration: none; }
sup.cite a { color: #1a5fb4; }
ul, ol { margin: 0.5em 0 0.5em 2em; }
li { margin-bottom: 3pt; }
table { border-collapse: collapse; margin: 8pt 0; width: 100%; }
th, td { border: 1px solid #999; padding: 5pt 8pt; font-size: 10pt; }
th { background: #f0f0f0; }
pre {
    background: #f6f8fa; border: 1px solid #e1e4e8; border-radius: 4px;
    padding: 8pt 10pt; font-size: 9.5pt; white-space: pre-wrap;
    font-family: 'Noto Sans Mono CJK SC', 'Sarasa Mono SC', Consolas, monospace;
}
code {
    font-family: 'Noto Sans Mono CJK SC', Consolas, monospace;
    background: #f3f4f6; padding: 1px 4px; border-radius: 3px; font-size: 9.5pt;
}
pre code { background: none; padding: 0; }
blockquote {
    border-left: 3px solid #d1d5db; margin: 0.5em 0; padding: 2pt 12pt;
    color: #4b5563;
}
img { max-width: 100%; }
hr { border: none; border-top: 1px solid #d1d5db; margin: 12pt 0; }
h2#references { margin-top: 20pt; }
ol.references { font-size: 9.5pt; line-height: 1.5; }
ol.references li { margin-bottom: 4pt; word-break: break-all; }
""".strip()


def _render_weasyprint(body_html: str, out: Path, base_dir: Path, warnings: list[str]) -> bool:
    """用 WeasyPrint 渲染 HTML → PDF。成功返回 True；依赖缺失/渲染失败返回 False。

    WeasyPrint 需要系统 Pango 库（Docker 镜像已装 libpango 等）；Windows 本地
    缺 libgobject 时 import 会抛 OSError，此时回退 xhtml2pdf。
    """
    try:
        from weasyprint import HTML, CSS
    except Exception as e:  # ImportError / OSError（缺 Pango 等系统库）
        warnings.append(f"WeasyPrint 不可用（{type(e).__name__}: {e}），已回退 xhtml2pdf 渲染")
        logger.warning(warnings[-1])
        return False
    try:
        full_html = (
            '<!DOCTYPE html><html><head><meta charset="utf-8"></head>'
            f"<body>{body_html}</body></html>"
        )
        HTML(string=full_html, base_url=str(base_dir)).write_pdf(
            str(out), stylesheets=[CSS(string=_WPDF_CSS)]
        )
        return True
    except Exception as e:
        logger.warning(f"WeasyPrint 渲染失败，回退 xhtml2pdf: {e}")
        warnings.append(f"WeasyPrint 渲染失败已回退: {e}")
        return False


def _link_callback_factory(base_dir: Path):
    """解析相对图片/资源 URI（相对 Markdown 所在目录）。"""
    def link_callback(uri, rel):
        if uri.startswith("file:"):
            from urllib.parse import unquote, urlparse
            return unquote(urlparse(uri).path)
        if uri.startswith(("http://", "https://", "data:")):
            return uri
        p = Path(uri)
        if p.is_absolute() and p.exists():
            return str(p)
        cand = base_dir / uri
        if cand.exists():
            return str(cand)
        return uri
    return link_callback


# --- 标准脚注 → 上标引用 + 参考文献列表（移植自 citation_md.py） ---

_RE_DEF = re.compile(r"^\[\^([^\]\s]+)\]:\s?(.*)$")
_RE_REF = re.compile(r"\[\^([^\]\s]+)\](?!:)")
_RE_URL = re.compile(r"https?://\S+")
_RE_CODE_SPAN = re.compile(r"```.*?```|~~~.*?~~~|``.*?``|`[^`\n]*`", re.DOTALL)
_RE_FENCE = re.compile(r"^\s*(```|~~~)")

# URL 作为去重键时剥离的尾随标点
_URL_TRAILING = ".,;:!?)]}>\"'、，。；：）】》”’"


def _clean_url(url: str) -> str:
    return url.rstrip(_URL_TRAILING)


def _extract_url(text: str) -> str:
    m = _RE_URL.search(text)
    return _clean_url(m.group(0)) if m else ""


def _parse_footnote_defs(lines: list) -> tuple[dict, set]:
    """解析脚注定义行，跳过围栏代码块；返回 (定义 dict, 需剥离的行号集合)。"""
    defs: dict[str, str] = {}
    strip_idx: set = set()

    i, n = 0, len(lines)
    in_fence = False
    while i < n:
        if _RE_FENCE.match(lines[i]):
            in_fence = not in_fence
            i += 1
            continue
        if in_fence:
            i += 1
            continue
        m = _RE_DEF.match(lines[i])
        if not m:
            i += 1
            continue
        fid, first = m.group(1), m.group(2)
        parts = [first.strip()]
        strip_idx.add(i)
        j = i + 1
        while j < n:
            line = lines[j]
            if line.strip() == "":
                k = j + 1
                while k < n and lines[k].strip() == "":
                    k += 1
                if k < n and (lines[k].startswith("    ") or lines[k].startswith("\t")):
                    strip_idx.update(range(j, k))
                    j = k
                    continue
                break
            if line.startswith("    ") or line.startswith("\t"):
                parts.append(line.strip())
                strip_idx.add(j)
                j += 1
                continue
            break
        text = " ".join(p for p in parts if p).strip()
        if fid in defs:
            logger.warning(f"脚注定义 id [^{fid}] 重复，保留第一个")
        else:
            defs[fid] = text
        i = j

    return defs, strip_idx


def _map_outside_code(text: str, fn) -> str:
    """只对代码块/行内代码之外的文本应用 fn。"""
    out = []
    last = 0
    for m in _RE_CODE_SPAN.finditer(text):
        out.append(fn(text[last:m.start()]))
        out.append(m.group(0))
        last = m.end()
    out.append(fn(text[last:]))
    return "".join(out)


def _noncode_segments(text: str) -> list:
    segs = []
    last = 0
    for m in _RE_CODE_SPAN.finditer(text):
        segs.append(text[last:m.start()])
        last = m.end()
    segs.append(text[last:])
    return segs


def _linkify_ref(text: str) -> str:
    """HTML 转义脚注定义文本，并把其中的 URL 变成可点击链接。"""
    m = _RE_URL.search(text)
    if not m:
        return html.escape(text)
    url = _clean_url(m.group(0))
    before = html.escape(text[:m.start()])
    after = html.escape(text[m.start() + len(url):])
    safe_url = html.escape(url, quote=True)
    return f'{before}<a href="{safe_url}">{html.escape(url)}</a>{after}'


def _resolve_citations(markdown_content: str) -> dict:
    """解析正文脚注引用与定义，完成 URL 去重编号。"""
    lines = markdown_content.split("\n")
    defs, strip_idx = _parse_footnote_defs(lines)
    id_url = {fid: _extract_url(text) for fid, text in defs.items()}
    body = "\n".join(line for idx, line in enumerate(lines) if idx not in strip_idx)

    id_to_num: dict[str, int] = {}
    url_to_num: dict[str, int] = {}
    num_to_text: dict[int, str] = {}
    next_num = 1
    unresolved: set = set()

    def _assign(fid: str) -> int:
        nonlocal next_num
        if fid in id_to_num:
            return id_to_num[fid]
        url = id_url.get(fid, "")
        if url and url in url_to_num:
            num = url_to_num[url]
        else:
            num = next_num
            next_num += 1
            num_to_text[num] = defs[fid]
            if url:
                url_to_num[url] = num
        id_to_num[fid] = num
        return num

    for seg in _noncode_segments(body):
        for m in _RE_REF.finditer(seg):
            fid = m.group(1)
            if fid not in defs:
                unresolved.add(fid)
                continue
            _assign(fid)

    return {
        "body": body, "defs": defs,
        "id_to_num": id_to_num, "num_to_text": num_to_text,
        "unresolved": unresolved,
    }


def _convert_citations_for_pdf(markdown_content: str,
                               references_heading: str = "参考文献") -> tuple[str, int, list]:
    """把标准 Markdown 脚注转换为 上标锚点链接 + 文末参考文献列表。

    Returns:
        (转换后的 Markdown（含内联 HTML）, 去重后引用数, 警告列表)
    """
    warnings: list[str] = []
    r = _resolve_citations(markdown_content)
    if not r["defs"]:
        return markdown_content, 0, warnings

    if r["unresolved"]:
        warnings.append(
            f"{len(r['unresolved'])} 个脚注引用缺少定义，已原样保留: "
            f"{sorted(r['unresolved'])[:20]}"
        )

    id_to_num, num_to_text = r["id_to_num"], r["num_to_text"]

    def _sub(m):
        fid = m.group(1)
        if fid not in id_to_num:
            return m.group(0)
        num = id_to_num[fid]
        return f'<sup class="cite"><a href="#ref-{num}">[{num}]</a></sup>'

    converted_body = _map_outside_code(r["body"], lambda seg: _RE_REF.sub(_sub, seg))

    ref_items = [
        f'<li id="ref-{num}"><a name="ref-{num}"></a>{_linkify_ref(num_to_text[num])}</li>'
        for num in sorted(num_to_text)
    ]
    references_html = (
        f'\n\n<h2 id="references">{html.escape(references_heading)}</h2>\n'
        f'<ol class="references">\n' + "\n".join(ref_items) + "\n</ol>\n"
    )

    return converted_body + references_html, len(num_to_text), warnings


def md_to_pdf(md_content: Optional[str] = None, file_path: Optional[str] = None,
              output_path: Optional[str] = None,
              references_heading: str = "参考文献") -> dict:
    """Markdown 转 PDF（支持表格、代码块、标准脚注转上标引用，自动探测 CJK 字体）。

    Args:
        md_content: Markdown 文本（与 file_path 二选一，同时传入时优先 md_content）。
        file_path: Markdown 文件路径（.md，UTF-8）。
        output_path: 输出 PDF 路径，缺省时写入 exports_dir。
        references_heading: 文末参考文献小节标题，默认 "参考文献"。

    Returns:
        {"file_path": str, "citations": int, "warnings": [str], "font": str}
    """
    if not md_content and not file_path:
        return {"error": "md_content 与 file_path 必须提供一个"}

    # 1. 读取 Markdown 内容，并确定资源相对路径的基准目录
    if md_content:
        markdown_content = md_content
        base_dir = Path(settings.temp_dir).resolve()
    else:
        md_path = Path(str(file_path))
        if not md_path.exists():
            return {"error": f"Markdown 文件不存在: {file_path}"}
        try:
            markdown_content = md_path.read_text(encoding="utf-8")
        except Exception as e:
            return {"error": f"Markdown 文件读取失败: {e}"}
        base_dir = md_path.parent

    try:
        import markdown2
        from xhtml2pdf import pisa
    except ImportError as e:
        return {"error": f"缺少 Markdown 转 PDF 依赖: {e}"}

    warnings: list[str] = []

    # 2. 脚注预处理：上标锚点 + 参考文献列表
    try:
        transformed, n_cite, cite_warnings = _convert_citations_for_pdf(
            markdown_content, references_heading=references_heading
        )
        warnings.extend(cite_warnings)
    except Exception as e:
        logger.warning(f"脚注预处理失败，按原文继续: {e}")
        transformed, n_cite = markdown_content, 0
        warnings.append(f"脚注预处理失败，已跳过: {e}")

    # 3. Markdown → HTML
    try:
        body_html = markdown2.markdown(transformed, extras=_MD_EXTRAS)
    except Exception as e:
        return {"error": f"Markdown 解析失败: {e}"}

    # 4. 渲染 PDF：优先 WeasyPrint（Pango 系统字体自动处理中文，排版接近浏览器），
    #    依赖缺失（如 Windows 本地缺 libgobject）或渲染失败时回退 xhtml2pdf
    out = _make_output_path(".pdf", output_path, stem="document")
    engine, font_name = "", ""
    if _render_weasyprint(body_html, out, base_dir, warnings):
        engine, font_name = "weasyprint", "system (Pango)"
    else:
        # 回退路径：CJK 字体探测（.ttc 提取子字体为 .ttf）→ 注册进 reportlab → CSS 包装
        detected_font = _find_cjk_font()
        if detected_font:
            prepared, font_warning = _prepare_cjk_font(detected_font)
            if font_warning:
                warnings.append(font_warning)
                logger.warning(font_warning)
            elif prepared:
                font_name = _register_cjk_font(prepared)
                if not font_name:
                    warnings.append(f"CJK 字体 {prepared} 注册失败，中文可能无法正常渲染")
                    logger.warning(warnings[-1])
        if not font_name and not detected_font:
            warnings.append(
                "未找到 CJK 字体，中文可能无法正常渲染（可设置环境变量 KIMI_CJK_FONT 指定字体文件）"
            )
            logger.warning(warnings[-1])

        full_html = (
            '<!DOCTYPE html><html><head><meta charset="utf-8">'
            f"<style>{_build_pdf_css(font_name)}</style></head>"
            f"<body>{body_html}</body></html>"
        )
        try:
            with open(out, "wb") as f:
                result = pisa.CreatePDF(
                    full_html, dest=f, encoding="utf-8",
                    link_callback=_link_callback_factory(base_dir),
                )
            if result.err:
                return {"error": f"PDF 生成失败（xhtml2pdf 报告 {result.err} 个错误）"}
        except Exception as e:
            logger.warning(f"PDF 生成失败: {e}")
            return {"error": f"PDF 生成失败: {e}"}
        engine = "xhtml2pdf"

    return {
        "file_path": str(out),
        "citations": n_cite,
        "warnings": warnings,
        "font": font_name,
        "engine": engine,
    }


# ---------------------------------------------------------------------------
# 统一调度入口（供 agent_tools function 型工具单点注册）
# ---------------------------------------------------------------------------

PDF_ACTIONS = (
    "form_info", "form_fill", "merge", "split", "rotate", "crop",
    "meta_get", "meta_set", "md_to_pdf",
)


def pdf_tools(action: str, file_path: Optional[str] = None,
              file_paths: Optional[list] = None, data: Optional[dict] = None,
              output_path: Optional[str] = None, output_dir: Optional[str] = None,
              degrees: int = 90, pages: Optional[str] = None,
              box: Optional[str] = None, md_content: Optional[str] = None,
              references_heading: str = "参考文献") -> dict:
    """PDF 工具集统一入口，按 action 分发到具体操作。

    Args:
        action: 操作类型。
            form_info  列出 PDF 表单字段（需 file_path）；
            form_fill  填写 PDF 表单（需 file_path、data={字段名: 值}）；
            merge      合并多个 PDF（需 file_paths=[路径...]）；
            split      拆分 PDF 为单页（需 file_path）；
            rotate     旋转页面（需 file_path、degrees=90/180/270，可选 pages="1-3,5"）；
            crop       裁剪页面（需 file_path、box="left,bottom,right,top"，可选 pages）；
            meta_get   读取元数据（需 file_path）；
            meta_set   写入元数据（需 file_path、data={Title/Author/...}）；
            md_to_pdf  Markdown 转 PDF（需 md_content 或 file_path 指向 .md）。
        file_path: 输入文件路径（PDF 或 .md，按 action 而定）。
        file_paths: 输入文件路径列表（merge 专用）。
        data: 字典参数（form_fill 的字段值 / meta_set 的元数据）。
        output_path: 输出文件路径，缺省写入 exports_dir。
        output_dir: 输出目录（split 专用），缺省在 exports_dir 下新建 uuid 子目录。
        degrees: 旋转角度 90/180/270（rotate 专用，默认 90）。
        pages: 页码范围 "1-3,5"（rotate/crop 专用，缺省全部页）。
        box: 裁剪框 "left,bottom,right,top"，单位 pt（crop 专用）。
        md_content: Markdown 文本（md_to_pdf 专用，与 file_path 二选一）。
        references_heading: 参考文献小节标题（md_to_pdf 专用）。

    Returns:
        各具体操作返回的 dict（含 file_path 或 error）。
    """
    if action == "form_info":
        return pdf_form_info(file_path)
    if action == "form_fill":
        if data is None:
            return {"error": "form_fill 需要参数 data（{字段名: 值}）"}
        return pdf_form_fill(file_path, data, output_path)
    if action == "merge":
        if not file_paths:
            return {"error": "merge 需要参数 file_paths（PDF 路径列表）"}
        return pdf_pages_merge(file_paths, output_path)
    if action == "split":
        return pdf_pages_split(file_path, output_dir)
    if action == "rotate":
        return pdf_pages_rotate(file_path, degrees, pages, output_path)
    if action == "crop":
        if not box:
            return {"error": "crop 需要参数 box（\"left,bottom,right,top\"，单位 pt）"}
        return pdf_pages_crop(file_path, box, pages, output_path)
    if action == "meta_get":
        return pdf_meta_get(file_path)
    if action == "meta_set":
        if data is None:
            return {"error": "meta_set 需要参数 data（{Title/Author/...}）"}
        return pdf_meta_set(file_path, data, output_path)
    if action == "md_to_pdf":
        return md_to_pdf(md_content, file_path, output_path, references_heading)
    return {"error": f"不支持的 action: {action}，支持: {', '.join(PDF_ACTIONS)}"}
