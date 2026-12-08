"""sql_translate 单元测试：SQL 跨库方言转换（规则引擎）。"""

import pytest

import src.tools.sql_translate as st


class TestMcToDws:
    """MaxCompute → DWS/GaussDB。"""

    def test_dateadd_interval(self):
        r = st.sql_translate_core(
            "SELECT DATEADD(dt, 1, 'dd') FROM t", "maxcompute", "dws"
        )
        assert r["success"], r
        assert "dt + INTERVAL" in r["target_sql"]
        assert r["needs_manual_review"] is False

    def test_dateadd_negative(self):
        r = st.sql_translate_core(
            "SELECT DATEADD(dt, -3, 'mm') FROM t", "maxcompute", "dws"
        )
        assert r["success"], r
        assert "dt - INTERVAL" in r["target_sql"]
        assert "'3 month'" in r["target_sql"]

    def test_datediff_to_date_part(self):
        r = st.sql_translate_core(
            "SELECT DATEDIFF(d1, d2, 'dd') FROM t", "maxcompute", "dws"
        )
        assert r["success"], r
        assert "DATE_PART('day'" in r["target_sql"]
        # 按天差值属于语义转换，标记人工复核
        assert r["needs_manual_review"] is True
        assert any("DATEDIFF" in w for w in r["warnings"])

    def test_datetrunc(self):
        r = st.sql_translate_core(
            "SELECT DATETRUNC(dt, 'mm') FROM t", "maxcompute", "dws"
        )
        assert r["success"], r
        assert "DATE_TRUNC('MONTH'" in r["target_sql"].upper()

    def test_to_char_format_case(self):
        r = st.sql_translate_core(
            "SELECT TO_CHAR(dt, 'yyyy-MM-dd hh:mi:ss') FROM t", "maxcompute", "dws"
        )
        assert r["success"], r
        assert "TO_CHAR(dt, 'YYYY-MM-DD HH24:MI:SS')" in r["target_sql"]
        assert any(c["type"] == "func" or c["type"] == "func_rename" for c in r["change_log"])

    def test_last_day_decode(self):
        r = st.sql_translate_core(
            "SELECT LAST_DAY(dt), DECODE(s, 1, 'A', 'X') FROM t", "maxcompute", "dws"
        )
        assert r["success"], r
        assert "DATE_TRUNC('MONTH'" in r["target_sql"].upper() or "DATE_TRUNC('month'" in r["target_sql"].lower()
        assert "CASE WHEN" in r["target_sql"]

    def test_collect_set_list(self):
        r = st.sql_translate_core(
            "SELECT COLLECT_SET(x), COLLECT_LIST(y) FROM t GROUP BY g", "maxcompute", "dws"
        )
        assert r["success"], r
        assert "ARRAY_AGG(x)" in r["target_sql"]
        assert "ARRAY_AGG(y)" in r["target_sql"]
        assert "FILTER" not in r["target_sql"]  # 修复 sqlglot 重复 FILTER bug

    def test_unix_timestamp_weekofyear(self):
        r = st.sql_translate_core(
            "SELECT UNIX_TIMESTAMP(dt), WEEKOFYEAR(dt) FROM t", "maxcompute", "dws"
        )
        assert r["success"], r
        assert "EXTRACT(EPOCH FROM dt)" in r["target_sql"]
        assert "EXTRACT(WEEK FROM dt)" in r["target_sql"]

    def test_insert_overwrite(self):
        r = st.sql_translate_core(
            "INSERT OVERWRITE TABLE t PARTITION (p='2024') SELECT 1", "maxcompute", "dws"
        )
        assert r["success"], r
        assert "INSERT OVERWRITE INTO t" in r["target_sql"]


class TestDwsToMc:
    """DWS/GaussDB → MaxCompute。"""

    def test_concat_and_position(self):
        r = st.sql_translate_core(
            "SELECT a || b AS x FROM t WHERE POSITION('a' IN c) > 0", "dws", "maxcompute"
        )
        assert r["success"], r
        assert "CONCAT(a, b)" in r["target_sql"]
        assert "INSTR(" in r["target_sql"]

    def test_identifier_escaping(self):
        r = st.sql_translate_core(
            'SELECT "t"."col" FROM "t"', "dws", "maxcompute"
        )
        assert r["success"], r
        assert "`t`.`col`" in r["target_sql"]

    def test_extract_fields(self):
        r = st.sql_translate_core(
            "SELECT EXTRACT(WEEK FROM dt), EXTRACT(EPOCH FROM dt), EXTRACT(YEAR FROM dt) FROM t",
            "dws", "maxcompute",
        )
        assert r["success"], r
        assert "WEEKOFYEAR(dt)" in r["target_sql"]
        assert "UNIX_TIMESTAMP(dt)" in r["target_sql"]
        assert "YEAR(dt)" in r["target_sql"]

    def test_array_agg_distinct(self):
        r = st.sql_translate_core(
            "SELECT ARRAY_AGG(DISTINCT x) FROM t", "dws", "maxcompute"
        )
        assert r["success"], r
        assert "COLLECT_SET(x)" in r["target_sql"]

    def test_array_agg_plain(self):
        r = st.sql_translate_core(
            "SELECT ARRAY_AGG(x) FROM t", "dws", "maxcompute"
        )
        assert r["success"], r
        assert "COLLECT_LIST(x)" in r["target_sql"]

    def test_extract_dow_warns(self):
        r = st.sql_translate_core(
            "SELECT EXTRACT(DOW FROM dt) FROM t", "dws", "maxcompute"
        )
        assert r["success"], r  # 不阻断
        assert r["needs_manual_review"] is True
        assert any("DOW" in w for w in r["warnings"])


class TestGenericAndValidation:
    def test_same_dialect_noop(self):
        r = st.sql_translate_core("SELECT 1", "dws", "gaussdb")
        assert r["success"] and r["needs_manual_review"] is False
        assert "无需转换" in r["warnings"][0]

    def test_multi_statement(self):
        r = st.sql_translate_core(
            "SELECT 1; SELECT 2", "dws", "maxcompute"
        )
        assert r["success"], r
        assert len(r["target_sql"].split(";")) == 2

    def test_unknown_function_strict_blocks(self):
        r = st.sql_translate_core(
            "SELECT MY_UNKNOWN_FN(x) FROM t", "maxcompute", "dws"
        )
        assert r["success"] is False  # strict_mode=true 拒绝静默转换
        assert r["needs_manual_review"] is True
        assert any("MY_UNKNOWN_FN" in w for w in r["warnings"])

    def test_unknown_function_lenient(self):
        r = st.sql_translate_core(
            "SELECT MY_UNKNOWN_FN(x) FROM t", "maxcompute", "dws", strict_mode=False
        )
        assert r["success"] is True  # 尽力转换
        assert r["needs_manual_review"] is True

    def test_invalid_dialect(self):
        with pytest.raises(ValueError):
            st.sql_translate_core("SELECT 1", "nosuchdb", "dws")

    def test_empty_input(self):
        import asyncio
        r = asyncio.run(st.sql_translate(source_sql="  ", source_db="dws", target_db="maxcompute"))
        assert "error" in r


class TestLlmRefineFallback:
    def test_llm_refine_skipped_without_model(self, monkeypatch):
        """未配置 sql-translate 路由模型时，llm_refine 静默跳过（降级回规则引擎结果）。"""
        import asyncio
        async def fake_get_model(*a, **kw):
            return None
        monkeypatch.setattr(st, "_llm_refine", fake_get_model)
        r = asyncio.run(st.sql_translate(
            "SELECT DATEADD(dt, 1, 'dd') FROM t", "maxcompute", "dws",
            strict_mode=False, llm_refine=True,
        ))
        assert "error" not in r
        assert "dt + INTERVAL" in r["target_sql"]
