"""pdf_tools.md_to_pdf 测试：Markdown → PDF（WeasyPrint 优先 / xhtml2pdf 回退）。

验证点：
- 基础 Markdown（标题/列表/代码块/表格）能生成 PDF 且文件有效；
- 标准脚注转上标引用 + 文末参考文献；
- 中文字体渲染（PDF 可被 pymupdf 提取文本且包含预期中文）；
- WeasyPrint 不可用（缺 Pango 等系统库）时自动回退 xhtml2pdf，不抛异常；
- 返回结构含 engine 字段（weasyprint / xhtml2pdf）。
"""

import os

import pytest

import src.tools.pdf_tools as pt

MD_SAMPLE = """# 测试报告

## 摘要

这是一段**中文**正文，验证 Markdown 转 PDF 的排版与字体[^src1]。

| 项目 | 金额 |
|---|---|
| 土方 | 3800 |
| 混凝土 | 5200 |

```python
def hello():
    return "你好"
```

- 要点一
- 要点二

[^src1]: 示例来源。2026-08-13。https://example.com/src1
"""


class FakeSettings:
    exports_dir = None
    temp_dir = None


@pytest.fixture
def fake_settings(tmp_path, monkeypatch):
    fs = FakeSettings()
    fs.exports_dir = str(tmp_path / "exports")
    fs.temp_dir = str(tmp_path / "temp")
    (tmp_path / "exports").mkdir(parents=True, exist_ok=True)
    (tmp_path / "temp").mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(pt, "settings", fs)
    return fs


def _extract_text(pdf_path: str) -> str:
    try:
        import fitz  # pymupdf
        doc = fitz.open(pdf_path)
        return "\n".join(page.get_text() for page in doc)
    except Exception:
        return ""


class TestMdToPdf:
    def test_generates_valid_pdf(self, fake_settings):
        r = pt.md_to_pdf(md_content=MD_SAMPLE)
        assert "error" not in r, r
        assert os.path.isfile(r["file_path"])
        assert os.path.getsize(r["file_path"]) > 2000
        assert r["engine"] in ("weasyprint", "xhtml2pdf")
        assert r["citations"] >= 1

    def test_pdf_contains_content(self, fake_settings):
        r = pt.md_to_pdf(md_content=MD_SAMPLE)
        text = _extract_text(r["file_path"])
        if text:
            # 中文正文与表格数据应出现在 PDF 文本层（字体可用时）
            assert "摘要" in text
            assert "混凝土" in text
            assert "5200" in text

    def test_footnotes_to_references(self, fake_settings):
        r = pt.md_to_pdf(md_content=MD_SAMPLE)
        assert r["citations"] == 1
        text = _extract_text(r["file_path"])
        if text:
            assert "参考文献" in text
            assert "示例来源" in text

    def test_file_path_input(self, fake_settings, tmp_path):
        md = tmp_path / "doc.md"
        md.write_text(MD_SAMPLE, encoding="utf-8")
        r = pt.md_to_pdf(file_path=str(md))
        assert "error" not in r, r
        assert os.path.isfile(r["file_path"])

    def test_missing_input(self, fake_settings):
        assert "error" in pt.md_to_pdf()

    def test_weasyprint_fallback_on_unavailable(self, fake_settings, monkeypatch):
        """WeasyPrint import 失败（如 Windows 缺 Pango）时回退 xhtml2pdf 且不抛异常。"""
        import builtins
        real_import = builtins.__import__

        def fake_import(name, *a, **kw):
            if name == "weasyprint":
                raise OSError("cannot load library 'libgobject-2.0-0'")
            return real_import(name, *a, **kw)

        monkeypatch.setattr(builtins, "__import__", fake_import)
        r = pt.md_to_pdf(md_content=MD_SAMPLE)
        assert "error" not in r, r
        assert r["engine"] == "xhtml2pdf"
        assert any("回退 xhtml2pdf" in w for w in r["warnings"])
        assert os.path.isfile(r["file_path"])

    def test_weasyprint_fallback_on_render_failure(self, fake_settings, monkeypatch):
        """WeasyPrint 渲染抛异常时回退 xhtml2pdf。"""
        import builtins
        real_import = builtins.__import__

        class FakeHTML:
            def __init__(self, *a, **kw):
                pass

            def write_pdf(self, *a, **kw):
                raise RuntimeError("render boom")

        class FakeCSS:
            def __init__(self, *a, **kw):
                pass

        def fake_import(name, *a, **kw):
            if name == "weasyprint":
                mod = type("weasyprint", (), {"HTML": FakeHTML, "CSS": FakeCSS})()
                return mod
            return real_import(name, *a, **kw)

        monkeypatch.setattr(builtins, "__import__", fake_import)
        r = pt.md_to_pdf(md_content=MD_SAMPLE)
        assert "error" not in r, r
        assert r["engine"] == "xhtml2pdf"
        assert os.path.isfile(r["file_path"])

    def test_weasyprint_primary_path(self, fake_settings, monkeypatch):
        """WeasyPrint 可用时优先走 weasyprint 引擎（render 被真实调用则记录）。"""
        import builtins
        real_import = builtins.__import__
        calls = []

        class FakeHTML:
            def __init__(self, *a, **kw):
                calls.append(("html", kw.get("base_url")))

            def write_pdf(self, target, stylesheets=None):
                calls.append(("write", target, len(stylesheets or [])))
                # 写入一个最小的合法 PDF 占位（真实渲染由容器端到端覆盖）
                with open(target, "wb") as f:
                    f.write(b"%PDF-1.4\n% mock\n")

        class FakeCSS:
            def __init__(self, string=None):
                calls.append(("css", bool(string)))

        def fake_import(name, *a, **kw):
            if name == "weasyprint":
                return type("weasyprint", (), {"HTML": FakeHTML, "CSS": FakeCSS})()
            return real_import(name, *a, **kw)

        monkeypatch.setattr(builtins, "__import__", fake_import)
        r = pt.md_to_pdf(md_content=MD_SAMPLE)
        assert r["engine"] == "weasyprint"
        assert r["font"] == "system (Pango)"
        assert any(c[0] == "html" for c in calls)
        assert any(c[0] == "write" for c in calls)
        assert os.path.isfile(r["file_path"])


class TestPdfToolsAction:
    def test_action_md_to_pdf(self, fake_settings):
        from src.tools.pdf_tools import pdf_tools
        r = pdf_tools(action="md_to_pdf", md_content=MD_SAMPLE)
        assert "error" not in r, r
        assert os.path.isfile(r["file_path"])
