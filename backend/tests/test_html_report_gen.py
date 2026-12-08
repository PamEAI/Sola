"""html_report_gen 单元测试：自包含 HTML 报告生成。"""

import asyncio
import re

import pytest

import src.tools._export as export_mod
import src.tools.html_report_gen as hg


@pytest.fixture
def fake_settings(tmp_path, monkeypatch):
    class Fake:
        exports_dir = str(tmp_path / "exports")

    monkeypatch.setattr(hg, "settings", Fake)
    monkeypatch.setattr(export_mod, "settings", Fake)
    return Fake


def run(coro):
    return asyncio.run(coro)


MIN_SPEC = {
    "title": "测试报告",
    "subtitle": "副标题",
    "source": "测试数据",
    "kpis": [{"label": "总量", "value": "100", "unit": "亿", "change": "+5%", "tone": "up"}],
    "sections": [
        {
            "id": "s1", "title": "趋势", "desc": "描述",
            "charts": [
                {"id": "trend", "title": "趋势图", "type": "bar",
                 "x": ["一月", "二月"], "series": [{"name": "值", "data": [10, 20]}]}
            ],
            "tables": [{"headers": ["项", "值"], "rows": [["A", "1"]]}],
            "insights": ["要点一", "要点二"],
        }
    ],
    "footer": "页脚",
}


class TestGenerate:
    def test_basic_report(self, fake_settings):
        r = run(hg.html_report_gen(**MIN_SPEC))
        assert "error" not in r, r
        html = open(r["file_path"], encoding="utf-8").read()
        assert "<title>测试报告</title>" in html
        assert 'id="c0_0_trend"' in html
        assert "echarts.init" in html
        assert "要点一" in html and "要点二" in html
        assert "100" in html  # KPI
        assert r["size"] > 100000  # 内联 echarts ~1MB
        assert r["type"] == "text/html"

    def test_output_in_exports(self, fake_settings):
        r = run(hg.html_report_gen(**MIN_SPEC))
        assert str(fake_settings.exports_dir) in r["file_path"]

    def test_all_chart_types(self, fake_settings):
        spec = dict(MIN_SPEC)
        spec["sections"] = [{
            "id": "t", "title": "类型",
            "charts": [
                {"id": "a", "type": "line", "x": [1, 2], "series": [{"name": "l", "data": [1, 2]}]},
                {"id": "b", "type": "bar_line", "x": [1, 2],
                 "series": [{"name": "b", "data": [3, 4]}, {"name": "l2", "type": "line", "data": [1, 1]}]},
                {"id": "c", "type": "pie", "series": [{"name": "p", "data": [10, 20], "labels": ["甲", "乙"]}]},
                {"id": "d", "type": "hbar", "x": ["A", "B"],
                 "series": [{"name": "h", "data": [5, -3]}]},
                {"id": "e", "type": "stack", "x": [1, 2],
                 "series": [{"name": "s1", "data": [1, 2]}, {"name": "s2", "data": [3, 4]}]},
            ],
        }]
        r = run(hg.html_report_gen(**spec))
        assert "error" not in r, r
        html = open(r["file_path"], encoding="utf-8").read()
        for cid in ("c0_0_a", "c0_1_b", "c0_2_c", "c0_3_d", "c0_4_e"):
            assert f'id="{cid}"' in html

    def test_missing_title(self, fake_settings):
        r = run(hg.html_report_gen(title="  "))
        assert "error" in r

    def test_sections_not_list(self, fake_settings):
        r = run(hg.html_report_gen(title="x", sections="bad"))
        assert "error" in r


class TestChartOption:
    def test_bar_gradient(self):
        opt = hg._chart_option_public({"type": "bar", "x": [1], "series": [{"name": "a", "data": [1]}]})
        assert opt["series"][0]["itemStyle"]["color"]["type"] == "linear"

    def test_hbar_negative_red(self):
        opt = hg._chart_option_public({"type": "hbar", "x": ["A"], "series": [{"name": "a", "data": [-3]}]})
        assert opt["yAxis"]["type"] == "category"
        assert opt["series"][0]["data"][0]["itemStyle"]["color"] == hg.DOWN

    def test_bar_line_second_axis(self):
        opt = hg._chart_option_public({
            "type": "bar_line", "x": [1],
            "series": [{"name": "b", "data": [1]}, {"name": "l", "type": "line", "data": [2]}],
        })
        assert opt["yAxis"][1]["type"] == "value"
        assert opt["series"][1]["yAxisIndex"] == 1

    def test_pie_data(self):
        opt = hg._chart_option_public({"type": "pie", "series": [{"name": "p", "data": [10, 20], "labels": ["甲", "乙"]}]})
        assert [d["name"] for d in opt["series"][0]["data"]] == ["甲", "乙"]

    def test_duplicate_chart_ids_deduped(self, fake_settings):
        """重复 chart id 在最终 HTML 中仍唯一（前缀序号）。"""
        spec = dict(MIN_SPEC)
        spec["sections"] = [{"id": "s", "title": "t", "charts": [
            {"id": "same", "x": [1], "series": [{"name": "a", "data": [1]}]},
            {"id": "same", "x": [1], "series": [{"name": "b", "data": [2]}]},
        ]}]
        r = run(hg.html_report_gen(**spec))
        html = open(r["file_path"], encoding="utf-8").read()
        ids = re.findall(r'id="(c\d+_\d+_same)"', html)
        assert len(ids) == 2 and ids[0] != ids[1]
