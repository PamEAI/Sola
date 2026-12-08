"""sql_guard 单元测试：SQL 只读安全闸门（静态校验）。"""

import src.tools.sql_guard as sg


class TestSqlGuard:
    def test_select_star_blocked(self):
        r = sg.sql_guard_core("SELECT * FROM orders")
        assert r["safe"] is False
        assert any("SELECT *" in v for v in r["violations"])

    def test_normal_query_passes(self):
        r = sg.sql_guard_core("SELECT id, name FROM orders WHERE amount > 100 LIMIT 10")
        assert r["safe"] is True
        assert r["tables_used"] == ["orders"]

    def test_dml_blocked(self):
        for sql in ("DELETE FROM orders WHERE id=1", "INSERT INTO t VALUES (1)",
                    "UPDATE t SET a=1", "DROP TABLE t", "ALTER TABLE t ADD c int",
                    "TRUNCATE TABLE t"):
            r = sg.sql_guard_core(sql)
            assert r["safe"] is False, sql

    def test_multi_statement_any_unsafe(self):
        r = sg.sql_guard_core("SELECT id FROM orders; DELETE FROM orders")
        assert r["safe"] is False
        assert r["statement_count"] == 2

    def test_whitelist_enforced(self):
        r = sg.sql_guard_core("SELECT id FROM salary", allowed_tables=["orders"])
        assert r["safe"] is False
        assert any("salary" in v for v in r["violations"])

    def test_whitelist_schema_table(self):
        r = sg.sql_guard_core(
            "SELECT a.id, b.id FROM orders a JOIN public.users b ON a.uid=b.id",
            allowed_tables=["orders", "public.users"],
        )
        assert r["safe"] is True
        assert set(r["tables_used"]) == {"orders", "public.users"}

    def test_require_limit(self):
        assert sg.sql_guard_core("SELECT id FROM orders", require_limit=True)["safe"] is False
        assert sg.sql_guard_core("SELECT id FROM orders LIMIT 5", require_limit=True)["safe"] is True

    def test_subquery_passes(self):
        r = sg.sql_guard_core("SELECT o.id FROM orders o WHERE o.x = (SELECT MAX(x) FROM orders)")
        assert r["safe"] is True

    def test_cte_passes(self):
        r = sg.sql_guard_core("WITH a AS (SELECT id FROM orders) SELECT * FROM a")
        assert r["safe"] is False  # SELECT * 仍拦截

    def test_empty_input(self):
        assert "error" in sg.sql_guard_core("  ")

    def test_unsupported_engine(self):
        assert "error" in sg.sql_guard_core("SELECT 1", engine="nosuch")

    def test_parse_error_unsafe(self):
        r = sg.sql_guard_core("SELECT FROM WHERE")
        assert r["safe"] is False
