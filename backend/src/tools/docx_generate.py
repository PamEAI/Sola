"""DOCX 生成工具（Markdown → Word，python-docx 实现，不依赖 Pandoc）。

将 Markdown 文本渲染为 Word 文档，支持：标题层级（# ~ ####）、正文段落、
粗体 / 斜体 / 行内代码、无序 / 有序列表、GFM 管道表格、代码块、引用块。

标准 Markdown 脚注（正文 ``[^id]`` 引用 + ``[^id]: 定义``）按源管线的编号
逻辑处理：解析定义 → 按 URL 去重 → 按正文首次出现顺序编号；正文中渲染为
上标引用编号（内部超链接，可点击跳转），文末自动生成「参考文献」集中列表。
编号逻辑移植自 ``update/skills/docx/scripts/md2docx/citation_md.py``，但
不经过 Pandoc，直接用 python-docx 生成 OOXML（python-docx 无法创建真 Word
脚注对象，故采用「上标编号 + 文末列表」方案）。

入口函数 ``docx_generate`` 为普通同步函数，供 agent_tools executor 以
``func(**params)`` 调用；返回 JSON 可序列化 dict，出错时返回
``{"error": "中文错误描述"}``。输出文件统一写入 ``settings.exports_dir``，
文件名带 uuid 前缀防冲突。
"""

import logging
import re
import uuid
from pathlib import Path
from typing import Any, Optional

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.opc.constants import RELATIONSHIP_TYPE as RT
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt

from src.config import settings

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# 字体与样式常量
# ---------------------------------------------------------------------------

_BODY_ASCII_FONT = "Times New Roman"   # 正文西文字体
_BODY_EAST_ASIA_FONT = "宋体"          # 正文中文字体
_HEADING_FONT = "Microsoft YaHei"      # 标题中/西文字体
_CODE_FONT = "Consolas"                # 代码西文字体
_CODE_BLOCK_FILL = "F5F5F5"            # 代码块段落底纹
_CODE_INLINE_FILL = "F2F2F2"           # 行内代码底纹
_TABLE_HEADER_FILL = "DEEAF6"          # 表头底纹

_ALIGN_MAP = {
    "left": WD_ALIGN_PARAGRAPH.LEFT,
    "center": WD_ALIGN_PARAGRAPH.CENTER,
    "right": WD_ALIGN_PARAGRAPH.RIGHT,
}

# ---------------------------------------------------------------------------
# 标准 Markdown 脚注解析（移植自 md2docx/citation_md.py 的编号逻辑）
# ---------------------------------------------------------------------------

# 脚注定义行： `[^id]: text...`（id 不含 `]` 与空白）
_RE_DEF = re.compile(r"^\[\^([^\]\s]+)\]:\s?(.*)$")
# 正文脚注引用： `[^id]` 且后面不紧跟 `:`（冒号表示定义行）
_RE_REF = re.compile(r"\[\^([^\]\s]+)\](?!:)")
# URL 提取（去重键）
_RE_URL = re.compile(r"https?://\S+")
# 行级围栏标记
_RE_FENCE = re.compile(r"^\s*(```|~~~)")

# URL 末尾可能被贪婪匹配吞入的标点
_URL_TRAILING = ".,;:!?)]}>\"'、，。；：）】》”’"


def _clean_url(url: str) -> str:
    """去掉贪婪匹配吞入的尾部标点。"""
    return url.rstrip(_URL_TRAILING)


def _extract_url(text: str) -> str:
    m = _RE_URL.search(text)
    return _clean_url(m.group(0)) if m else ""


def _parse_footnote_defs(lines: list) -> tuple:
    """解析脚注定义，支持缩进续行；围栏代码块内的 ``[^id]:`` 不算定义。

    Returns:
        (id -> 完整定义文本, 需要从正文中剔除的行号集合)
    """
    defs: dict = {}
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
        # 续行：缩进 >=4 空格或 Tab 的行，或其后的空行仍接续缩进内容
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


def _resolve_citations(markdown_content: str) -> dict:
    """解析正文脚注引用与定义，完成 URL 去重与按首次出现编号。"""
    lines = markdown_content.split("\n")
    defs, strip_idx = _parse_footnote_defs(lines)
    id_url = {fid: _extract_url(text) for fid, text in defs.items()}
    body = "\n".join(line for idx, line in enumerate(lines) if idx not in strip_idx)

    id_to_num: dict = {}
    url_to_num: dict = {}
    num_to_text: dict = {}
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

    # 按正文首次出现顺序编号；围栏代码块内的 [^id] 不参与编号
    in_fence = False
    for line in body.split("\n"):
        if _RE_FENCE.match(line):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        for m in _RE_REF.finditer(line):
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


# ---------------------------------------------------------------------------
# Markdown 块级解析
# ---------------------------------------------------------------------------

_RE_HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*#*\s*$")
_RE_FENCE_OPEN = re.compile(r"^\s*(```+|~~~+)\s*(.*?)\s*$")
_RE_UL = re.compile(r"^(\s*)[-*+]\s+(.*)$")
_RE_OL = re.compile(r"^(\s*)\d{1,9}[.)]\s+(.*)$")
_RE_QUOTE = re.compile(r"^\s*>\s?(.*)$")
_RE_HR = re.compile(r"^\s*((-\s*){3,}|(\*\s*){3,}|(_\s*){3,})$")
_RE_TABLE_SEP = re.compile(r"^\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?\s*$")


def _is_cjk(ch: str) -> bool:
    return "一" <= ch <= "鿿" or "　" <= ch <= "〿" or "＀" <= ch <= "￯"


def _join_wrapped(lines: list) -> str:
    """聚合段落内的换行：两侧均为 CJK 字符时直接拼接，否则补一个空格。"""
    out = lines[0] if lines else ""
    for nxt in lines[1:]:
        if out and nxt and _is_cjk(out[-1]) and _is_cjk(nxt[0]):
            out += nxt
        else:
            out += " " + nxt
    return out


def _split_row(line: str) -> list:
    """切分 GFM 表格行，支持 ``\\|`` 转义。"""
    s = line.strip()
    if s.startswith("|"):
        s = s[1:]
    if s.endswith("|"):
        s = s[:-1]
    cells = re.split(r"(?<!\\)\|", s)
    return [c.strip().replace("\\|", "|") for c in cells]


def _parse_aligns(sep_line: str) -> list:
    """从分隔行解析列对齐方式（:--- 左 / :---: 中 / ---: 右）。"""
    aligns = []
    for cell in _split_row(sep_line):
        c = cell.replace(" ", "")
        if c.startswith(":") and c.endswith(":"):
            aligns.append("center")
        elif c.endswith(":"):
            aligns.append("right")
        else:
            aligns.append("left")
    return aligns


def _is_table_start(lines: list, i: int, n: int) -> bool:
    """当前行含 ``|`` 且下一行为表格分隔行时视为表格开始。"""
    return "|" in lines[i] and i + 1 < n and bool(_RE_TABLE_SEP.match(lines[i + 1]))


def _starts_block(lines: list, i: int, n: int) -> bool:
    """判断第 i 行是否开启一个新的块级元素（用于段落聚合的终止条件）。"""
    line = lines[i]
    return bool(
        _RE_FENCE_OPEN.match(line)
        or _RE_HEADING.match(line)
        or _RE_HR.match(line)
        or _RE_QUOTE.match(line)
        or _RE_UL.match(line)
        or _RE_OL.match(line)
        or _is_table_start(lines, i, n)
    )


def _parse_blocks(body: str, warnings: list) -> list:
    """把 Markdown 正文切分为块级元素列表。

    块元组格式：
        ("heading", level, text) / ("para", text) / ("code", [lines])
        ("table", header, aligns, rows) / ("quote", text)
        ("list", ordered, level, text)
    """
    lines = body.split("\n")
    blocks: list = []
    i, n = 0, len(lines)
    hr_count = 0

    while i < n:
        line = lines[i]
        if line.strip() == "":
            i += 1
            continue

        # 围栏代码块
        m = _RE_FENCE_OPEN.match(line)
        if m:
            fence = m.group(1)
            close_re = re.compile(r"^\s*" + re.escape(fence[0]) + "{" + str(len(fence)) + r",}\s*$")
            code_lines: list = []
            i += 1
            while i < n and not close_re.match(lines[i]):
                code_lines.append(lines[i])
                i += 1
            i += 1  # 跳过闭合行（未闭合则自然到文末）
            blocks.append(("code", code_lines))
            continue

        # ATX 标题
        m = _RE_HEADING.match(line)
        if m:
            blocks.append(("heading", len(m.group(1)), m.group(2).strip()))
            i += 1
            continue

        # 水平线（跳过并计数）
        if _RE_HR.match(line):
            hr_count += 1
            i += 1
            continue

        # GFM 表格
        if _is_table_start(lines, i, n):
            header = _split_row(line)
            aligns = _parse_aligns(lines[i + 1])
            rows: list = []
            i += 2
            while i < n and lines[i].strip() and "|" in lines[i]:
                rows.append(_split_row(lines[i]))
                i += 1
            blocks.append(("table", header, aligns, rows))
            continue

        # 引用块（连续 > 行聚合为一个段落）
        m = _RE_QUOTE.match(line)
        if m:
            qlines: list = []
            while i < n:
                qm = _RE_QUOTE.match(lines[i])
                if not qm:
                    break
                qlines.append(qm.group(1))
                i += 1
            blocks.append(("quote", _join_wrapped([q.strip() for q in qlines if q.strip()] or [""])))
            continue

        # 无序 / 有序列表项
        mul = _RE_UL.match(line)
        mol = _RE_OL.match(line)
        if mul or mol:
            m2 = mul or mol
            indent = len(m2.group(1).expandtabs(4)) // 2
            blocks.append(("list", mol is not None, min(indent, 2), m2.group(2).strip()))
            i += 1
            continue

        # 普通段落：聚合到空行或下一个块级元素为止
        paras = [line.strip()]
        i += 1
        while i < n and lines[i].strip() and not _starts_block(lines, i, n):
            paras.append(lines[i].strip())
            i += 1
        blocks.append(("para", _join_wrapped(paras)))

    if hr_count:
        warnings.append(f"{hr_count} 条水平线已忽略（生成的 Word 中不渲染）")
    return blocks


# ---------------------------------------------------------------------------
# python-docx 底层辅助
# ---------------------------------------------------------------------------

def _set_style_fonts(doc, style_name: str, ascii_font: str, east_asia_font: str,
                     size: Optional[Pt] = None) -> None:
    """设置样式的西文与东亚字体（东亚字体需写 rPr.rFonts 的 w:eastAsia）。"""
    try:
        style = doc.styles[style_name]
    except KeyError:
        return
    style.font.name = ascii_font
    if size is not None:
        style.font.size = size
    rpr = style.element.get_or_add_rPr()
    rfonts = rpr.get_or_add_rFonts()
    rfonts.set(qn("w:eastAsia"), east_asia_font)


def _set_run_fonts(run, ascii_font: str, east_asia_font: str) -> None:
    """设置单个 run 的西文与东亚字体。"""
    run.font.name = ascii_font
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.get_or_add_rFonts()
    rfonts.set(qn("w:eastAsia"), east_asia_font)


def _shade_paragraph(p, fill: str) -> None:
    """给段落加底纹（用于代码块背景）。"""
    ppr = p._p.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:fill"), fill)
    ppr.append(shd)


def _shade_run(run, fill: str) -> None:
    """给 run 加底纹（用于行内代码背景）。"""
    rpr = run._element.get_or_add_rPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:fill"), fill)
    rpr.append(shd)


def _shade_cell(cell, fill: str) -> None:
    """给表格单元格加底纹（用于表头）。"""
    tcPr = cell._tc.get_or_add_tcPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:fill"), fill)
    tcPr.append(shd)


def _add_bookmark(p, name: str, bookmark_id: int) -> None:
    """在段落开头插入书签（供上标引文内部跳转）。"""
    start = OxmlElement("w:bookmarkStart")
    start.set(qn("w:id"), str(bookmark_id))
    start.set(qn("w:name"), name)
    end = OxmlElement("w:bookmarkEnd")
    end.set(qn("w:id"), str(bookmark_id))
    ppr = p._p.find(qn("w:pPr"))
    if ppr is not None:
        ppr.addnext(start)
    else:
        p._p.insert(0, start)
    p._p.append(end)


def _add_citation_ref(p, num: int) -> None:
    """追加上标引文编号（内部超链接，点击跳转到文末对应参考文献条目）。"""
    hyperlink = OxmlElement("w:hyperlink")
    hyperlink.set(qn("w:anchor"), f"_ref_{num}")
    run = OxmlElement("w:r")
    rpr = OxmlElement("w:rPr")
    vert = OxmlElement("w:vertAlign")
    vert.set(qn("w:val"), "superscript")
    rpr.append(vert)
    run.append(rpr)
    t = OxmlElement("w:t")
    t.text = f"[{num}]"
    run.append(t)
    hyperlink.append(run)
    p._p.append(hyperlink)


def _add_external_hyperlink(p, url: str, text: str) -> None:
    """追加外部超链接 run（蓝色下划线样式，用于 [text](url) 与参考文献 URL）。"""
    r_id = p.part.relate_to(url, RT.HYPERLINK, is_external=True)
    hyperlink = OxmlElement("w:hyperlink")
    hyperlink.set(qn("r:id"), r_id)
    run = OxmlElement("w:r")
    rpr = OxmlElement("w:rPr")
    rfonts = OxmlElement("w:rFonts")
    rfonts.set(qn("w:eastAsia"), _BODY_EAST_ASIA_FONT)
    rpr.append(rfonts)
    color = OxmlElement("w:color")
    color.set(qn("w:val"), "0563C1")
    rpr.append(color)
    u = OxmlElement("w:u")
    u.set(qn("w:val"), "single")
    rpr.append(u)
    run.append(rpr)
    t = OxmlElement("w:t")
    t.set(qn("xml:space"), "preserve")
    t.text = text
    run.append(t)
    hyperlink.append(run)
    p._p.append(hyperlink)


# ---------------------------------------------------------------------------
# 行内元素解析（粗体 / 斜体 / 行内代码 / 删除线 / 链接 / 图片 / 脚注引用）
# ---------------------------------------------------------------------------

_INLINE_PATTERNS = [
    r"!\[[^\]\n]*\]\([^)\n]*\)",            # 图片
    r"\[\^[^\]\s]+\](?!:)",                 # 脚注引用 [^id]
    r"\[[^\]\n]+\]\([^)\n]+\)",             # 链接 [text](url)
    r"`[^`\n]+`",                           # 行内代码
    r"\*\*\*[^*\n]+?\*\*\*",                # 粗斜体 ***x***
    r"___[^_\n]+?___",                      # 粗斜体 ___x___
    r"\*\*[^*\n]+?\*\*",                    # 粗体 **x**
    r"__[^_\n]+?__",                        # 粗体 __x__
    r"~~[^~\n]+?~~",                        # 删除线 ~~x~~
    r"(?<![A-Za-z0-9])\*[^*\n]+?\*",        # 斜体 *x*（避免 2*3*5 误判）
    r"(?<![A-Za-z0-9])_[^_\n]+?_",          # 斜体 _x_
]
_RE_INLINE = re.compile("|".join(f"({p})" for p in _INLINE_PATTERNS))
_RE_IMG = re.compile(r"^!\[([^\]\n]*)\]\(([^)\n]*)\)$")
_RE_LINK = re.compile(r"^\[([^\]\n]+)\]\(([^)\n]+)\)$")


def _plain_run(p, text: str, bold: bool, italic: bool, strike: bool) -> None:
    if not text:
        return
    run = p.add_run(text)
    if bold:
        run.bold = True
    if italic:
        run.italic = True
    if strike:
        run.font.strike = True


def _add_inline_runs(p, text: str, cite_ctx: dict, warnings: list,
                     bold: bool = False, italic: bool = False,
                     strike: bool = False) -> None:
    """把一段 Markdown 行内文本渲染为 paragraph 的 run 序列。"""
    pos = 0
    for m in _RE_INLINE.finditer(text):
        if m.start() > pos:
            _plain_run(p, text[pos:m.start()], bold, italic, strike)
        tok = m.group(0)
        pos = m.end()

        if tok.startswith("!["):  # 图片 → 占位文本
            im = _RE_IMG.match(tok)
            alt = (im.group(1) or "未命名图片") if im else "未命名图片"
            _plain_run(p, f"[图片: {alt}]", bold, italic, strike)
            cite_ctx["image_count"] += 1
        elif tok.startswith("[^"):  # 脚注引用 → 上标编号
            fid = tok[2:-1]
            num = cite_ctx["id_to_num"].get(fid)
            if num is None:
                _plain_run(p, tok, bold, italic, strike)  # 未解析引用原样保留
            else:
                _add_citation_ref(p, num)
        elif tok.startswith("["):  # 链接
            lm = _RE_LINK.match(tok)
            label, url = (lm.group(1), lm.group(2).strip()) if lm else (tok, "")
            # 允许 "url \"title\"" 形式，仅取第一个空白前的部分作为地址
            url = url.split()[0] if url else ""
            if url.lower().startswith(("http://", "https://", "mailto:")):
                _add_external_hyperlink(p, url, label)
            else:
                _plain_run(p, label, bold, italic, strike)
                if not cite_ctx["link_warned"]:
                    cite_ctx["link_warned"] = True
                    warnings.append("存在非 http(s) 链接，已仅保留链接文字")
        elif tok.startswith("`"):  # 行内代码
            run = p.add_run(tok[1:-1])
            _set_run_fonts(run, _CODE_FONT, _BODY_EAST_ASIA_FONT)
            _shade_run(run, _CODE_INLINE_FILL)
        elif tok.startswith(("***", "___")):
            _add_inline_runs(p, tok[3:-3], cite_ctx, warnings, True, True, strike)
        elif tok.startswith(("**", "__")):
            _add_inline_runs(p, tok[2:-2], cite_ctx, warnings, True, italic, strike)
        elif tok.startswith("~~"):
            _add_inline_runs(p, tok[2:-2], cite_ctx, warnings, bold, italic, True)
        else:  # 斜体 *x* / _x_
            _add_inline_runs(p, tok[1:-1], cite_ctx, warnings, bold, True, strike)

    if pos < len(text):
        _plain_run(p, text[pos:], bold, italic, strike)


# ---------------------------------------------------------------------------
# 块级渲染
# ---------------------------------------------------------------------------

def _add_table(doc, header: list, aligns: list, rows: list,
               cite_ctx: dict, warnings: list) -> None:
    """渲染 GFM 管道表格：表头加粗加底纹，支持列对齐。"""
    ncols = max(len(header), 1)
    table = doc.add_table(rows=1 + len(rows), cols=ncols)
    try:
        table.style = "Table Grid"
    except KeyError:
        pass  # python-docx 默认模板自带 Table Grid，此处为防御性处理

    mismatch = 0
    for j in range(ncols):
        cell = table.rows[0].cells[j]
        _shade_cell(cell, _TABLE_HEADER_FILL)
        para = cell.paragraphs[0]
        _add_inline_runs(para, header[j] if j < len(header) else "",
                         cite_ctx, warnings, bold=True)
        para.alignment = _ALIGN_MAP.get(
            aligns[j] if j < len(aligns) else "left", WD_ALIGN_PARAGRAPH.LEFT)

    for i, row in enumerate(rows):
        if len(row) != ncols:
            mismatch += 1
        for j in range(ncols):
            para = table.rows[i + 1].cells[j].paragraphs[0]
            _add_inline_runs(para, row[j] if j < len(row) else "",
                             cite_ctx, warnings)
            para.alignment = _ALIGN_MAP.get(
                aligns[j] if j < len(aligns) else "left", WD_ALIGN_PARAGRAPH.LEFT)

    if mismatch:
        warnings.append(f"表格有 {mismatch} 行单元格数量与表头不一致，已截断或补空")


def _render_blocks(doc, blocks: list, cite_ctx: dict, warnings: list) -> tuple:
    """把块级元素渲染进文档，返回 (段落数, 表格数)。"""
    paragraphs = 0
    tables = 0
    clamped_levels: set = set()
    ol_counters: dict = {}
    prev_ol_level: Optional[int] = None
    list_style_warned = False

    for block in blocks:
        kind = block[0]
        if kind != "list":
            prev_ol_level = None

        if kind == "heading":
            level = block[1]
            if level > 4:
                clamped_levels.add(level)
                level = 4
            p = doc.add_paragraph(style=f"Heading {level}")
            _add_inline_runs(p, block[2], cite_ctx, warnings)
            paragraphs += 1

        elif kind == "para":
            p = doc.add_paragraph()
            _add_inline_runs(p, block[1], cite_ctx, warnings)
            paragraphs += 1

        elif kind == "code":
            for code_line in block[1]:
                p = doc.add_paragraph()
                _shade_paragraph(p, _CODE_BLOCK_FILL)
                pf = p.paragraph_format
                pf.space_before = Pt(0)
                pf.space_after = Pt(0)
                pf.left_indent = Cm(0.3)
                run = p.add_run(code_line)
                _set_run_fonts(run, _CODE_FONT, _BODY_EAST_ASIA_FONT)
                run.font.size = Pt(9.5)
                paragraphs += 1

        elif kind == "table":
            _add_table(doc, block[1], block[2], block[3], cite_ctx, warnings)
            tables += 1

        elif kind == "quote":
            try:
                p = doc.add_paragraph(style="Quote")
            except KeyError:
                p = doc.add_paragraph()
                p.paragraph_format.left_indent = Cm(0.75)
            _add_inline_runs(p, block[1], cite_ctx, warnings)
            paragraphs += 1

        elif kind == "list":
            _, ordered, level, text = block
            if ordered:
                if prev_ol_level != level:
                    ol_counters[level] = 0
                ol_counters[level] += 1
                prev_ol_level = level
            else:
                prev_ol_level = None
            base = "List Number" if ordered else "List Bullet"
            style_name = base if level == 0 else f"{base} {min(level + 1, 3)}"
            fallback_prefix = None
            try:
                p = doc.add_paragraph(style=style_name)
            except KeyError:
                p = doc.add_paragraph()
                p.paragraph_format.left_indent = Cm(0.75 * (level + 1))
                fallback_prefix = f"{ol_counters.get(level, 1)}. " if ordered else "• "
                if not list_style_warned:
                    list_style_warned = True
                    warnings.append("内置列表样式不可用，已降级为普通段落加前缀")
            if fallback_prefix:
                p.add_run(fallback_prefix)
            _add_inline_runs(p, text, cite_ctx, warnings)
            paragraphs += 1

    if clamped_levels:
        warnings.append(
            f"标题级别 H{max(clamped_levels)} 超出支持范围（仅支持 H1~H4），已降级为 H4")
    return paragraphs, tables


def _add_references_section(doc, cite_ctx: dict, references_heading: str,
                            warnings: list) -> int:
    """生成文末「参考文献」集中列表，每条带书签供正文上标编号跳转。"""
    num_to_text: dict = cite_ctx["num_to_text"]
    if not num_to_text:
        return 0

    h = doc.add_paragraph(style="Heading 1")
    h.add_run(references_heading or "参考文献")
    count = 1

    for num in sorted(num_to_text):
        p = doc.add_paragraph()
        _add_bookmark(p, f"_ref_{num}", 9000 + num)
        p.add_run(f"[{num}] ")
        text = num_to_text[num]
        m = _RE_URL.search(text)
        if m:
            url = _clean_url(m.group(0))
            _add_inline_runs(p, text[:m.start()], cite_ctx, warnings)
            _add_external_hyperlink(p, url, url)
            _add_inline_runs(p, text[m.start() + len(url):], cite_ctx, warnings)
        else:
            _add_inline_runs(p, text, cite_ctx, warnings)
        count += 1
    return count


# ---------------------------------------------------------------------------
# 入口函数
# ---------------------------------------------------------------------------

def docx_generate(md_content: str = None, file_path: str = None,
                  output_filename: str = None, title: str = None,
                  references_heading: str = "参考文献") -> dict:
    """Markdown 转 Word（python-docx 实现，支持标准脚注转上标引文）。

    Args:
        md_content: Markdown 文本（与 file_path 二选一，同时传入时优先 md_content）。
        file_path: Markdown 文件路径（.md，UTF-8）。
        output_filename: 输出文件名（仅取文件名部分，自动补 .docx 后缀并加 uuid 前缀）。
        title: 文档标题（可选，使用 Title 样式置于文首）。
        references_heading: 文末参考文献小节标题，默认 "参考文献"。

    Returns:
        {"file_path": str, "paragraphs": int, "tables": int,
         "citations": int, "warnings": [str]}
    """
    if not md_content and not file_path:
        return {"error": "md_content 与 file_path 必须提供一个"}

    # 1. 读取 Markdown 内容
    if md_content:
        markdown_content = md_content
    else:
        md_path = Path(str(file_path))
        if not md_path.exists():
            return {"error": f"Markdown 文件不存在: {file_path}"}
        if not md_path.is_file():
            return {"error": f"路径不是文件: {file_path}"}
        try:
            markdown_content = md_path.read_text(encoding="utf-8")
        except Exception as e:
            return {"error": f"Markdown 文件读取失败: {e}"}

    warnings: list = []

    try:
        # 2. 脚注预处理：解析定义 → URL 去重 → 按首次出现编号
        resolved = _resolve_citations(markdown_content)
        if resolved["unresolved"]:
            warnings.append(
                f"{len(resolved['unresolved'])} 个脚注引用缺少定义，已按原文保留: "
                f"{sorted(resolved['unresolved'])[:20]}")
        cite_ctx: dict[str, Any] = {
            "id_to_num": resolved["id_to_num"],
            "num_to_text": resolved["num_to_text"],
            "image_count": 0,
            "link_warned": False,
        }

        # 3. 块级解析
        blocks = _parse_blocks(resolved["body"], warnings)

        # 4. 构建文档：先设置全局字体（正文宋体 / 标题微软雅黑，含东亚字体）
        doc = Document()
        _set_style_fonts(doc, "Normal", _BODY_ASCII_FONT, _BODY_EAST_ASIA_FONT, Pt(11))
        for style_name in ("Title", "Heading 1", "Heading 2", "Heading 3", "Heading 4"):
            _set_style_fonts(doc, style_name, _HEADING_FONT, _HEADING_FONT)

        paragraphs = 0
        if title and str(title).strip():
            p = doc.add_paragraph(style="Title")
            _add_inline_runs(p, str(title).strip(), cite_ctx, warnings)
            paragraphs += 1

        # 5. 渲染正文
        body_paragraphs, tables = _render_blocks(doc, blocks, cite_ctx, warnings)
        paragraphs += body_paragraphs

        # 6. 文末参考文献集中列表
        paragraphs += _add_references_section(doc, cite_ctx, references_heading, warnings)

        if cite_ctx["image_count"]:
            warnings.append(
                f"{cite_ctx['image_count']} 处图片未嵌入，已用占位文本标注"
                "（docx 生成暂不支持图片嵌入）")

        # 7. 输出到 exports_dir，文件名加 uuid 前缀防冲突
        exports = Path(settings.exports_dir).resolve()
        exports.mkdir(parents=True, exist_ok=True)
        prefix = uuid.uuid4().hex[:8]
        if output_filename:
            safe_name = Path(str(output_filename)).name  # 仅取文件名，防止目录逃逸
            if not safe_name.lower().endswith(".docx"):
                safe_name += ".docx"
            file_name = f"{prefix}_{safe_name}"
        else:
            file_name = f"{prefix}_document.docx"
        out_path = exports / file_name

        doc.save(str(out_path))
        logger.info(
            f"DOCX 生成完成: {out_path}（段落 {paragraphs}，表格 {tables}，"
            f"引文 {len(cite_ctx['num_to_text'])}）")

        return {
            "file_path": str(out_path),
            "paragraphs": paragraphs,
            "tables": tables,
            "citations": len(cite_ctx["num_to_text"]),
            "warnings": warnings,
        }
    except Exception as e:
        logger.exception("DOCX 生成失败")
        return {"error": f"DOCX 生成失败: {e}"}
