"""html_report_gen —— 自包含数据分析 HTML 报告生成（内联 ECharts，离线可打开）。

输入一份结构化报告 spec（标题 / KPI 卡片 / 分章节的图表·表格·洞察），
输出一个暗/浅双主题的 HTML 报告文件，**内联 echarts.min.js**（~1MB），
用户下载后双击即可离线查看全部图表（不依赖外网 CDN）；页面右上角内置
主题切换按钮，偏好记忆在 localStorage，默认跟随系统 prefers-color-scheme。

产物经 :func:`export_file` 收敛到 ``settings.exports_dir``，走平台「生成文件」下载卡片。

报告 spec 结构（JSON）::

    {
      "title": "报告标题",
      "subtitle": "副标题",
      "source": "数据来源说明",
      "kpis": [{"label": "上半年GDP", "value": "2189.2", "unit": "亿元",
                "change": "+7.65%", "tone": "up"}],   // tone: up/down/neutral
      "sections": [
        {
          "id": "growth", "title": "增长全景", "desc": "小节说明",
          "charts": [
            {"id": "gdpTrend", "title": "GDP 总量与增速",
             "type": "bar_line",                          // bar/line/bar_line/pie/hbar/stack
             "x": ["2019","2020","2021"],
             "y_name": "GDP(亿元)",
             "series": [{"name": "总量", "type": "bar", "data": [2837, 2886, 3231]},
                        {"name": "增速", "type": "line", "data": [6.2, 3.4, 6.6]}]}
          ],
          "tables": [{"headers": ["产业","增加值"], "rows": [["第一产业","75.3"],["第二产业","1269.2"]]}],
          "insights": ["洞察一……", "洞察二……"],
          "metrics": [{"value": "31.5%", "desc": "占全省比重"}]
        }
      ],
      "footer": "页脚声明"
    }

图表类型:
- ``bar``      竖向柱状（主色渐变）
- ``line``     折线（绿色）
- ``bar_line`` 柱 + 折双轴（第一 series 柱 / 其余折线走右轴）
- ``pie``      环形（调色板）
- ``hbar``     横向条形（正值绿 / 负值红，适合增速对比）
- ``stack``    堆叠柱状
"""

import json
import re
import uuid
from pathlib import Path
from typing import Any, Optional

from src.config import settings
from src.tools._export import export_file

TEMPLATE_DIR = Path(__file__).parent / "report_templates"
_ECHARTS_JS = (TEMPLATE_DIR / "echarts.min.js").read_text(encoding="utf-8")

# 与模板配套的调色板（暗/浅主题通用，与 GDP 示例报告一致）
PALETTE = ["#6c7af7", "#6cf7c2", "#f7c96c", "#c96cf7", "#f76c8b", "#4cc9f0", "#f4a261", "#5a607a"]
ACCENT = "#6c7af7"
UP = "#6cf7c2"
DOWN = "#f76c8b"

# 主题占位符：图表 option 中随主题变化的颜色不写死，由 HTML 内 JS
# 按当前主题（dark/light）把占位符递归替换为对应色值（见 _render_html 中的 REPORT_THEMES）
T_TEXT = "__T_TEXT__"            # tooltip 正文
T_MUTED = "__T_MUTED__"          # 坐标轴/图例/数据标签
T_GRID = "__T_GRID__"            # 网格线/轴线
T_TOOLTIP_BG = "__T_TOOLTIP_BG__"  # tooltip 背景
T_BORDER = "__T_BORDER__"        # tooltip 边框
T_CARD = "__T_CARD__"            # 卡片底色（pie 扇区描边）

_TITLE_RE = re.compile(r"[^\w\u4e00-\u9fff-]+")


def _safe_filename(title: str) -> str:
    return (_TITLE_RE.sub("_", title).strip("_") or "report")[:40]


def _linear(color: str, dark: str) -> dict:
    return {
        "type": "linear", "x": 0, "y": 0, "x2": 0, "y2": 1,
        "colorStops": [{"offset": 0, "color": color}, {"offset": 1, "color": dark}],
    }


def _chart_option(spec: dict) -> dict:
    """报告图表 DSL → ECharts option。"""
    ctype = (spec.get("type") or "bar").lower()
    series_spec = spec.get("series") or []
    x = spec.get("x") or []
    name = spec.get("name", "数值")

    base = {
        "textStyle": {"fontFamily": "PingFang SC, Microsoft YaHei, sans-serif"},
        "tooltip": {
            "trigger": "axis" if ctype != "pie" else "item",
            "backgroundColor": T_TOOLTIP_BG,
            "borderColor": T_BORDER,
            "textStyle": {"color": T_TEXT},
            "padding": 12, "borderRadius": 8,
            "axisPointer": {"type": "shadow", "shadowStyle": {"color": "rgba(108,122,247,0.08)"}},
        },
        "legend": {"textStyle": {"color": T_MUTED}, "bottom": 0},
    }

    if ctype == "pie":
        data = []
        for i, s in enumerate(series_spec):
            vals = s.get("data") or []
            for j, v in enumerate(vals):
                data.append({"value": v, "name": s.get("labels")[j] if s.get("labels") else f"{s.get('name')} {j+1}",
                             "itemStyle": {"color": PALETTE[(i * 50 + j) % len(PALETTE)]}})
        base.update({
            "tooltip": {"trigger": "item", "backgroundColor": T_TOOLTIP_BG,
                        "borderColor": T_BORDER, "textStyle": {"color": T_TEXT},
                        "padding": 12, "borderRadius": 8, "formatter": "{b}：{d}%"},
            "legend": {"orient": "vertical", "right": 10, "top": "center", "textStyle": {"color": T_MUTED}},
            "series": [{
                "type": "pie", "radius": ["55%", "80%"], "center": ["40%", "50%"],
                "avoidLabelOverlap": True, "itemStyle": {"borderRadius": 8, "borderColor": T_CARD, "borderWidth": 2},
                "label": {"show": False}, "emphasis": {"label": {"show": False}},
                "data": data,
            }],
        })
        return base

    is_hbar = ctype == "hbar"
    is_stack = ctype == "stack"
    bar_line = ctype == "bar_line"

    option = dict(base)
    option["grid"] = {"left": 140 if is_hbar else 60, "right": 30, "top": 40, "bottom": 50, "containLabel": True}

    if is_hbar:
        option["xAxis"] = {"type": "value", "name": spec.get("y_name", ""),
                           "axisLabel": {"color": T_MUTED}, "splitLine": {"lineStyle": {"color": T_GRID}}}
        option["yAxis"] = {"type": "category", "data": x, "axisLabel": {"color": T_MUTED, "fontSize": 10}}
    else:
        option["xAxis"] = {"type": "category", "data": x,
                           "axisLine": {"lineStyle": {"color": T_GRID}},
                           "axisLabel": {"color": T_MUTED, "rotate": 25 if len(x) > 6 else 0, "fontSize": 10}}
        yaxes = [{"type": "value", "name": spec.get("y_name", ""),
                  "axisLine": {"show": False}, "splitLine": {"lineStyle": {"color": T_GRID}},
                  "axisLabel": {"color": T_MUTED}}]
        if bar_line:
            yaxes.append({"type": "value", "axisLine": {"show": False}, "splitLine": {"show": False},
                          "axisLabel": {"color": T_MUTED}})
        option["yAxis"] = yaxes

    series = []
    for i, s in enumerate(series_spec):
        stype = (s.get("type") or ("bar" if ctype in ("bar", "stack", "hbar", "bar_line") else "line"))
        sname = s.get("name", name if len(series_spec) == 1 else f"{name} {i+1}")
        item = {"name": sname, "type": stype, "data": s.get("data") or []}
        if bar_line and stype == "line":
            item["yAxisIndex"] = 1
        if stype == "bar":
            if is_hbar:
                item["data"] = [
                    {"value": v, "itemStyle": {"color": UP if (v or 0) >= 0 else DOWN,
                                                "borderRadius": [0, 4, 4, 0]}}
                    for v in (s.get("data") or [])
                ]
                item["barWidth"] = 14
            elif is_stack:
                item["itemStyle"] = {"color": PALETTE[i % len(PALETTE)]}
                item["stack"] = "total"
                item["barWidth"] = 40
            else:
                item["itemStyle"] = {"borderRadius": [4, 4, 0, 0],
                                     "color": _linear(PALETTE[i % len(PALETTE)], "#3b3f9e")}
                item["barWidth"] = 18
        elif stype == "line":
            item["itemStyle"] = {"color": PALETTE[(i + 1) % len(PALETTE)]}
            item["symbol"] = "circle"
            item["symbolSize"] = 7
            item["lineStyle"] = {"width": 2}
        item["label"] = {"show": True, "position": "top" if not is_hbar else "right",
                         "color": T_MUTED, "fontSize": 10}
        series.append(item)
    option["series"] = series
    return option


def _render_chart_script(si: int, charts: list[dict]) -> str:
    """图表 option 注册到全局 chartOpts，由主题 JS 统一 init/setOption（支持主题切换重绘）。"""
    parts = []
    for ci, spec in enumerate(charts):
        cid = f"c{si}_{ci}_{spec.get('id') or 'chart'}"
        opt = json.dumps(_chart_option(spec), ensure_ascii=False)
        parts.append(f'chartOpts["{cid}"] = {opt};')
    return "\n".join(parts)


def _render_html(payload: dict) -> str:
    title = payload["title"]
    subtitle = payload.get("subtitle", "")
    source = payload.get("source", "")
    footer = payload.get("footer", "")
    kpis = payload.get("kpis") or []
    sections = payload.get("sections") or []
    ts = payload.get("_timestamp", "")

    nav_items = "".join(
        f'<a href="#{s.get("id", f"sec{i}")}">{s.get("title", f"章节{i+1}")}</a>'
        for i, s in enumerate(sections)
    ) or '<a href="#kpi">报告</a>'

    kpi_html = ""
    if kpis:
        cards = []
        for k in kpis:
            tone = k.get("tone", "up")
            change_cls = "down" if tone == "down" else ""
            cards.append(
                f'<div class="kpi-card" style="--grad:linear-gradient(135deg,{ACCENT},#8b5cf6)">'
                f'<div class="kpi-label">{k.get("label", "")}</div>'
                f'<div class="kpi-value">{k.get("value", "")}<span class="kpi-unit">{k.get("unit", "")}</span></div>'
                f'<div class="kpi-change {change_cls}">{k.get("change", "")}</div></div>'
            )
        kpi_html = '<div class="kpi-grid">' + "".join(cards) + "</div>"

    sections_html = []
    for i, s in enumerate(sections):
        sid = s.get("id") or f"sec{i}"
        s_title = s.get("title") or f"章节 {i+1}"
        desc = s.get("desc", "")
        charts = s.get("charts") or []
        tables = s.get("tables") or []
        insights = s.get("insights") or []
        metrics = s.get("metrics") or []

        body = []
        if charts:
            grid_cls = "grid-2" if len(charts) >= 2 else ""
            chart_cards = []
            for j, c in enumerate(charts):
                cid = f"c{i}_{j}_{c.get('id') or 'chart'}"
                chart_cards.append(
                    f'<div class="card"><div class="card-title"><span class="dot" style="background:{PALETTE[j % len(PALETTE)]}"></span>'
                    f'{c.get("title", "")}</div><div id="{cid}" class="chart"></div></div>'
                )
            body.append(f'<div class="{grid_cls}">' + "".join(chart_cards) + "</div>")
        if metrics:
            metric_cards = "".join(
                f'<div class="metric-card" style="background:rgba(108,122,247,0.06)">'
                f'<div class="metric-value" style="color:{PALETTE[(i * 3 + j) % len(PALETTE)]}">'
                f'{m.get("value", "")}<span class="metric-unit">{m.get("unit", "")}</span></div>'
                f'<div class="metric-desc">{m.get("desc", "")}</div></div>'
                for j, m in enumerate(metrics)
            )
            body.append(f'<div class="metric-grid">{metric_cards}</div>')
        for t in tables:
            headers = "".join(f"<th>{h}</th>" for h in t.get("headers", []))
            rows = "".join(
                "<tr>" + "".join(f"<td>{c}</td>" for c in row) + "</tr>"
                for row in t.get("rows", [])
            )
            body.append(f'<table class="data-table"><thead><tr>{headers}</tr></thead><tbody>{rows}</tbody></table>')
        if insights:
            items = "".join(f"<li>{x}</li>" for x in insights)
            body.append(f'<div class="insight-box"><h4>要点洞察</h4><ul>{items}</ul></div>')

        sections_html.append(
            f'<div class="section" id="{sid}">'
            f'<div class="section-title"><span class="num">{i+1:02d}</span>{s_title}</div>'
            f'<div class="section-desc">{desc}</div>'
            + "".join(body) +
            "</div>"
        )

    chart_scripts = "\n".join(
        _render_chart_script(i, s.get("charts") or [])
        for i, s in enumerate(sections)
    )

    return f"""<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{title}</title>
<script>
// 尽早确定主题，避免页面先按暗色渲染再跳变：localStorage 记忆 > 系统 prefers-color-scheme > 默认暗色
(function(){{var t=null;try{{t=localStorage.getItem('sola-report-theme')}}catch(e){{}}if(!t){{t=(window.matchMedia&&window.matchMedia('(prefers-color-scheme: light)').matches)?'light':'dark'}}document.documentElement.setAttribute('data-theme',t);}})();
</script>
<script>
{_ECHARTS_JS}
</script>
<style>
  :root {{ --bg:#0f1117; --card:#181b22; --card-border:#232733; --text:#e0e3eb; --text-muted:#8b92a8;
           --text-strong:#ffffff; --text-accent:#a5b4fc; --text-faint:#5b6280; --nav-bg:rgba(15,17,23,0.95);
           --accent:{ACCENT}; --accent2:#f76c8b; --accent3:#6cf7c2; --accent4:#f7c96c; --accent5:#c96cf7; }}
  :root[data-theme="light"] {{ --bg:#f5f6fa; --card:#ffffff; --card-border:#e3e6ef; --text:#2a2e3a; --text-muted:#6b7186;
           --text-strong:#1a1d26; --text-accent:#4c5fd5; --text-faint:#9aa0b4; --nav-bg:rgba(255,255,255,0.92);
           --accent2:#d6336c; --accent3:#0d9463; }}
  * {{ margin:0; padding:0; box-sizing:border-box; }}
  html {{ scroll-behavior:smooth; }}
  body {{ font-family:"PingFang SC","Microsoft YaHei",sans-serif; background:var(--bg); color:var(--text); line-height:1.7; transition:background .3s,color .3s; }}
  .header {{ position:relative; padding:60px 40px 40px; text-align:center; background:linear-gradient(180deg,rgba(108,122,247,0.08) 0%,transparent 100%); border-bottom:1px solid var(--card-border); }}
  .header h1 {{ font-size:2.4rem; font-weight:700; background:linear-gradient(90deg,var(--text-strong),var(--text-accent)); -webkit-background-clip:text; -webkit-text-fill-color:transparent; margin-bottom:12px; letter-spacing:2px; }}
  .header .subtitle {{ color:var(--text-muted); font-size:1rem; margin-bottom:8px; }}
  .header .meta {{ color:var(--text-faint); font-size:0.85rem; }}
  .header .meta span {{ margin:0 12px; display:inline-block; }}
  .nav {{ position:sticky; top:0; z-index:100; background:var(--nav-bg); backdrop-filter:blur(10px); border-bottom:1px solid var(--card-border); display:flex; justify-content:center; gap:8px; padding:12px 20px; flex-wrap:wrap; }}
  .nav a {{ color:var(--text-muted); text-decoration:none; padding:6px 16px; border-radius:20px; font-size:0.85rem; transition:all 0.3s; border:1px solid transparent; }}
  .nav a:hover, .nav a.active {{ color:var(--text-strong); background:rgba(108,122,247,0.15); border-color:rgba(108,122,247,0.3); }}
  .container {{ max-width:1400px; margin:0 auto; padding:30px; }}
  .section {{ margin-bottom:50px; animation:fadeInUp 0.6s ease forwards; opacity:0; }}
  @keyframes fadeInUp {{ from {{ opacity:0; transform:translateY(20px); }} to {{ opacity:1; transform:translateY(0); }} }}
  .section > * + * {{ margin-top:20px; }}
  .section-title {{ font-size:1.4rem; font-weight:600; margin-bottom:6px; display:flex; align-items:center; gap:10px; }}
  .section-title .num {{ display:inline-flex; align-items:center; justify-content:center; width:32px; height:32px; border-radius:8px; background:linear-gradient(135deg,#6c7af7,#8b5cf6); color:#fff; font-size:0.9rem; font-weight:700; }}
  .section-desc {{ color:var(--text-muted); font-size:0.9rem; margin-bottom:24px; padding-left:42px; }}
  .grid-2 {{ display:grid; grid-template-columns:repeat(2,1fr); gap:20px; }}
  @media (max-width:1100px) {{ .grid-2 {{ grid-template-columns:1fr; }} }}
  .card {{ background:var(--card); border:1px solid var(--card-border); border-radius:16px; padding:24px; }}
  .card-title {{ font-size:1rem; font-weight:600; margin-bottom:16px; color:var(--text-strong); display:flex; align-items:center; gap:8px; }}
  .card-title .dot {{ width:8px; height:8px; border-radius:50%; }}
  .chart {{ width:100%; height:400px; }}
  .kpi-grid {{ display:grid; grid-template-columns:repeat(4,1fr); gap:20px; margin-bottom:40px; }}
  @media (max-width:900px) {{ .kpi-grid {{ grid-template-columns:repeat(2,1fr); }} }}
  .kpi-card {{ background:var(--card); border:1px solid var(--card-border); border-radius:16px; padding:24px; position:relative; overflow:hidden; }}
  .kpi-card::before {{ content:""; position:absolute; top:0; left:0; right:0; height:3px; background:var(--grad); }}
  .kpi-label {{ font-size:0.85rem; color:var(--text-muted); margin-bottom:8px; }}
  .kpi-value {{ font-size:2rem; font-weight:700; color:var(--text-strong); line-height:1; }}
  .kpi-unit {{ font-size:0.9rem; color:var(--text-muted); margin-left:4px; }}
  .kpi-change {{ margin-top:10px; font-size:0.85rem; display:inline-flex; align-items:center; gap:4px; padding:2px 8px; border-radius:6px; background:rgba(108,247,194,0.1); color:var(--accent3); }}
  .kpi-change.down {{ background:rgba(247,108,139,0.1); color:var(--accent2); }}
  .data-table {{ width:100%; border-collapse:collapse; font-size:0.85rem; }}
  .data-table th {{ text-align:left; padding:12px 16px; background:rgba(108,122,247,0.08); color:var(--text-accent); font-weight:500; border-bottom:1px solid var(--card-border); white-space:nowrap; }}
  .data-table td {{ padding:10px 16px; border-bottom:1px solid var(--card-border); color:var(--text); }}
  .data-table tr:hover td {{ background:rgba(108,122,247,0.04); }}
  .insight-box {{ background:linear-gradient(135deg,rgba(108,122,247,0.08),rgba(139,92,246,0.05)); border:1px solid rgba(108,122,247,0.2); border-radius:12px; padding:20px 24px; margin-top:20px; }}
  .insight-box h4 {{ color:var(--text-accent); font-size:0.95rem; margin-bottom:10px; }}
  .insight-box p,.insight-box li {{ color:var(--text-muted); font-size:0.88rem; line-height:1.8; }}
  .insight-box ul {{ padding-left:20px; }}
  .metric-grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(200px,1fr)); gap:16px; }}
  .metric-card {{ border-radius:10px; padding:16px; text-align:center; background:rgba(108,122,247,0.06); }}
  .metric-value {{ font-size:1.6rem; font-weight:700; line-height:1; }}
  .metric-unit {{ font-size:0.85rem; margin-left:2px; opacity:0.8; }}
  .metric-desc {{ font-size:0.8rem; color:var(--text-muted); margin-top:6px; }}
  .footer {{ text-align:center; padding:40px; color:var(--text-faint); font-size:0.8rem; border-top:1px solid var(--card-border); }}
  .theme-toggle {{ position:fixed; top:14px; right:18px; z-index:200; width:38px; height:38px; border-radius:50%;
    background:var(--card); border:1px solid var(--card-border); color:var(--text); font-size:1.05rem; cursor:pointer;
    display:flex; align-items:center; justify-content:center; transition:all .3s; box-shadow:0 2px 10px rgba(0,0,0,0.15); }}
  .theme-toggle:hover {{ border-color:var(--accent); transform:scale(1.08); }}
</style>
</head>
<body>

<button id="themeToggle" class="theme-toggle" type="button" title="切换暗色/浅色主题" aria-label="切换暗色/浅色主题">🌙</button>

<header class="header">
  <h1>{title}</h1>
  <p class="subtitle">{subtitle}</p>
  <p class="meta"><span>时间:{ts}</span>{('<span>来源:' + source + '</span>') if source else ''}</p>
</header>

<nav class="nav">{nav_items}</nav>

<div class="container">
<div class="section" id="kpi">
<div class="section-title"><span class="num">概览</span>核心指标</div>
<div class="section-desc">关键数据一览</div>
{kpi_html if kpi_html else '<div class="section-desc" style="padding-left:0">（无 KPI 数据）</div>'}
</div>
{''.join(sections_html)}
</div>

<footer class="footer">{footer}</footer>

<script>
var chartOpts = {{}};
{chart_scripts}

// 暗/浅主题：图表 option 中的占位符色值表（页面 CSS 变量见 :root[data-theme]）
var REPORT_THEMES = {{
  dark:  {{"{T_TEXT}":"#e0e3eb","{T_MUTED}":"#8b92a8","{T_GRID}":"rgba(255,255,255,0.05)","{T_TOOLTIP_BG}":"rgba(24,27,34,0.95)","{T_BORDER}":"#232733","{T_CARD}":"#181b22"}},
  light: {{"{T_TEXT}":"#2a2e3a","{T_MUTED}":"#6b7186","{T_GRID}":"rgba(0,0,0,0.07)","{T_TOOLTIP_BG}":"rgba(255,255,255,0.97)","{T_BORDER}":"#e3e6ef","{T_CARD}":"#ffffff"}}
}};
var charts = {{}};
for (var id in chartOpts) {{
  charts[id] = echarts.init(document.getElementById(id));
}}
function _resolveTheme(o, map) {{
  if (typeof o === 'string') return map[o] || o;
  if (o && typeof o === 'object') {{
    if (Array.isArray(o)) return o.map(function(v) {{ return _resolveTheme(v, map); }});
    var r = {{}};
    for (var k in o) r[k] = _resolveTheme(o[k], map);
    return r;
  }}
  return o;
}}
function applyTheme(t) {{
  if (!REPORT_THEMES[t]) t = 'dark';
  document.documentElement.setAttribute('data-theme', t);
  try {{ localStorage.setItem('sola-report-theme', t); }} catch (e) {{}}
  var map = REPORT_THEMES[t];
  for (var id in charts) {{ charts[id].setOption(_resolveTheme(chartOpts[id], map), true); }}
  var btn = document.getElementById('themeToggle');
  if (btn) btn.textContent = (t === 'dark') ? '☀️' : '🌙';
}}
document.getElementById('themeToggle').addEventListener('click', function () {{
  applyTheme(document.documentElement.getAttribute('data-theme') === 'light' ? 'dark' : 'light');
}});
// 初始渲染（主题已在 head 内联脚本中写入 data-theme）
applyTheme(document.documentElement.getAttribute('data-theme') || 'dark');
window.addEventListener('resize', function() {{ for (var id in charts) {{ charts[id].resize(); }} }});
(function(){{
  var links = document.querySelectorAll('.nav a');
  var secs = document.querySelectorAll('.section');
  window.addEventListener('scroll', function(){{
    var cur = '';
    secs.forEach(function(s){{ if (window.scrollY >= s.offsetTop - 120) cur = s.id; }});
    links.forEach(function(a){{ a.classList.toggle('active', a.getAttribute('href') === '#' + cur); }});
  }});
}})();
</script>

</body>
</html>"""


async def html_report_gen(
    title: str,
    subtitle: str = "",
    source: str = "",
    kpis: Optional[list[dict]] = None,
    sections: Optional[list[dict]] = None,
    footer: str = "",
) -> dict:
    """生成自包含数据分析 HTML 报告（内联 ECharts，离线可打开）。

    Args:
        title: 报告标题（必填）。
        subtitle: 副标题。
        source: 数据来源说明。
        kpis: KPI 卡片列表 [{label, value, unit, change, tone}]。
        sections: 章节列表 [{id, title, desc, charts, tables, insights, metrics}]。
        footer: 页脚声明。

    Returns:
        export_file 标准产物 dict {"file_path", "name", "size", "type"}；
        参数缺失时返回 {"error": ...}。
    """
    if not title or not str(title).strip():
        return {"error": "title 不能为空"}
    if sections is None:
        sections = []
    if not isinstance(sections, list):
        return {"error": "sections 必须是数组"}

    from datetime import datetime
    payload = {
        "title": str(title).strip(),
        "subtitle": str(subtitle or ""),
        "source": str(source or ""),
        "kpis": kpis or [],
        "sections": sections,
        "footer": str(footer or ""),
        "_timestamp": datetime.now().strftime("%Y-%m-%d"),
    }

    try:
        html = _render_html(payload)
    except Exception as e:  # noqa: BLE001
        return {"error": f"报告渲染失败: {e}"}

    safe = _safe_filename(payload["title"])
    out = Path(settings.exports_dir).resolve() / f"report_{uuid.uuid4().hex[:8]}_{safe}.html"
    out.parent.mkdir(parents=True, exist_ok=True)
    try:
        out.write_text(html, encoding="utf-8")
    except OSError as e:
        return {"error": f"报告写入失败: {e}"}

    return export_file(out, name=out.name)


def _chart_option_public(spec: dict) -> dict:
    """导出给单测/调试用的 option 组装函数。"""
    return _chart_option(spec)
