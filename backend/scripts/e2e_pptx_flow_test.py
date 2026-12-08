"""E2E：PPT 设计流程机制验证（check_only / finalize 分支 / FSM 下载卡片注入）。"""
import sys

sys.path.insert(0, "/app")

from src.tools.pptx_generate import pptx_generate
from src.tools.pptx_finalize import pptx_finalize
from src.api.agent import _enrich_fsm_chunk

MAIN = """title: 流程验证演示
size: [1280, 720]
theme:
  colors: {primary: "#000000", text: "#111111"}
  textStyles:
    title: {fontSize: 32}
pages:
  - pages/cover.page
"""

COVER = """pageType: cover
background: {type: solid, color: "$primary"}
elements:
  - elementId: t1
    elementType: text
    bounds: [100, 280, 1080, 90]
    content:
      style: "$title"
      color: "#FFFFFF"
      align: [center, middle]
      wrap: false
      text: |
        <p>流程验证演示</p>
"""

PKG = {"pptd_main": MAIN, "pages": {"pages/cover.page": COVER}}

# 1) check_only：干净包 → has_errors=False
r1 = pptx_generate(package=PKG, check_only=True)
print("check_only clean:", r1["summary"], "has_errors=", r1["has_errors"])
assert r1["has_errors"] is False and r1["errors"] == 0

# 2) check_only：坏包（主文件 pages 内联 map）→ has_errors=True
BAD_MAIN = MAIN.replace("- pages/cover.page", "- {inline: true}")
r2 = pptx_generate(package={"pptd_main": BAD_MAIN, "pages": {}}, check_only=True)
print("check_only bad: errors=", r2["errors"])
assert r2["has_errors"] is True

# 3) finalize ok 分支：用原包转换，注入主题
r3 = pptx_finalize('{"action": "ok"}', pptd_package=PKG, theme="ocean-depths")
print("finalize ok:", r3.get("file_path"), "pages=", r3.get("page_count"), "theme=", r3.get("theme"))
assert "error" not in r3 and r3["page_count"] == 1 and r3.get("theme") == "深海蓝"
assert r3["file_path"].endswith("流程验证演示.pptx"), r3["file_path"]

# 4) finalize retry 分支：用修正包转换
r4 = pptx_finalize(
    '{"action": "retry", "pptd_main": ' + __import__("json").dumps(MAIN) + ', "pages": {"pages/cover.page": ' + __import__("json").dumps(COVER) + '}}',
    pptd_package=None,
    theme="custom",
    output_filename="e2e_flow_retry.pptx",
)
print("finalize retry:", r4.get("file_path"), "pages=", r4.get("page_count"))
assert "error" not in r4 and r4["page_count"] == 1

# 5) FSM 下载卡片注入：tool_result 带 file_path 时应补 generated_files
chunk = {"type": "tool_result", "content": "ok", "data": {"step": 10, "result": r3}}
enriched = _enrich_fsm_chunk(chunk)
gf = enriched.get("generated_files", [])
print("generated_files:", gf)
assert len(gf) == 1 and gf[0]["url"].startswith("/api/v2/exports/")

print("ALL E2E OK")
