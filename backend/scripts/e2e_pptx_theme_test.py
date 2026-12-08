"""端到端验证：带主题生成 PPT 并检查产物。"""
import sys

sys.path.insert(0, "/app")

from src.tools.pptx_generate import pptx_generate

MAIN = """title: 端到端验证演示
size: [1280, 720]
theme:
  colors: {primary: "#000000", text: "#111111"}
  textStyles:
    title: {fontSize: 32}
pages:
  - pages/cover.page
  - pages/content.page
"""

COVER = """pageType: cover
background: {type: solid, color: "$primary"}
elements:
  - elementId: band
    elementType: shape
    bounds: [0, 470, 1280, 6]
    shapeName: rect
    fill: {type: solid, color: "$accent"}
  - elementId: t1
    elementType: text
    bounds: [100, 260, 1080, 90]
    content:
      style: "$title"
      color: "#FFFFFF"
      align: [center, middle]
      wrap: false
      text: |
        <p>端到端验证演示</p>
  - elementId: s1
    elementType: text
    bounds: [100, 370, 1080, 40]
    content:
      style: "$subtitle"
      color: "#FFFFFFCC"
      align: [center, middle]
      wrap: false
      text: |
        <p>主题注入验证 · 2026</p>
"""

CONTENT = """pageType: content
background: {type: solid, color: "$background"}
elements:
  - elementId: h1
    elementType: text
    bounds: [80, 50, 1120, 56]
    content:
      style: "$title"
      align: [left, middle]
      wrap: false
      text: |
        <p>核心成果</p>
  - elementId: line1
    elementType: shape
    bounds: [80, 118, 1120, 2]
    shapeName: rect
    fill: {type: solid, color: "$secondary"}
  - elementId: b1
    elementType: text
    bounds: [80, 160, 540, 420]
    content:
      style: "$body"
      align: [left, top]
      text: |
        <ul><li>主题注入生效，封面为深色背景</li><li>正文 18px 以上，层级清晰</li><li>第三项要点用于填充版面</li></ul>
  - elementId: b2
    elementType: text
    bounds: [660, 160, 540, 420]
    content:
      style: "$body"
      align: [left, top]
      text: |
        <ul><li>右栏内容与左栏对齐</li><li>三色体系一致</li><li>页码位于右下角</li></ul>
  - elementId: pn
    elementType: text
    bounds: [1180, 680, 80, 26]
    content:
      style: "$caption"
      align: [right, middle]
      wrap: false
      text: |
        <p>02</p>
"""

result = pptx_generate(
    MAIN,
    pages={"pages/cover.page": COVER, "pages/content.page": CONTENT},
    output_filename="e2e_theme_test.pptx",
    theme="tech-innovation",
)
print("RESULT:", result)
assert "error" not in result, result
assert result["page_count"] == 2, result
assert result.get("theme") == "科技创新"

# 校验产物 XML：封面应含主题 primary 色 #7C9FF0
import zipfile

with zipfile.ZipFile(result["file_path"]) as z:
    slide1 = z.read("ppt/slides/slide1.xml").decode("utf-8", errors="replace")
assert "7C9FF0" in slide1.upper(), "封面未找到主题主色 #7C9FF0"
print("E2E OK: file=%s pages=%d theme=%s" % (result["file_path"], result["page_count"], result["theme"]))
