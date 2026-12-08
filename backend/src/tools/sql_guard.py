"""sql_guard —— SQL 只读安全闸门（静态校验，零外部依赖执行路径）。

对齐「AutoSql 数据安全与性能防护 的三道核心闸门」第一道：
在 SQL 落库/执行前做静态解析校验，拦截危险语句、`SELECT *`、越权表访问，
并给出 LIMIT 注入建议。本工具**不连接数据库、不执行 SQL**，是纯静态护栏。

规则：
1. 只允许查询类语句（SELECT / WITH / EXPLAIN）；INSERT/UPDATE/DELETE/DROP/
   ALTER/CREATE/TRUNCATE/GRANT/REVOKE/MERGE/CALL/BEGIN/COMMIT/ROLLBACK 等一律拦截。
2. 禁止 `SELECT *`（性能与安全双红线，参照 template.yaml 规则）。
3. `allowed_tables` 白名单：SQL 用到的表不在清单内 → 违规；未传白名单时跳过此项。
4. 顶层查询无 LIMIT → 警告（建议注入，防止全表扫描），`require_limit=True` 时升级为违规。
5. 多语句逐条校验，任何一条违规整体 `safe=false`。

产物为结构化 JSON，供 Agent 或用户在把 SQL 交给外部执行前把关。
"""

import logging
from typing import Optional

import sqlglot
import sqlglot.expressions as exp

logger = logging.getLogger(__name__)

# 只读允许的语句类型
_ALLOWED_STMT = {"SELECT", "WITH", "EXPLAIN"}
# 明确拦截的语句类型（其余未知类型同样拦截，fail-closed）
_BLOCKED_STMT = {
    "INSERT", "UPDATE", "DELETE", "DROP", "ALTER", "CREATE", "TRUNCATE",
    "GRANT", "REVOKE", "MERGE", "CALL", "BEGIN", "COMMIT", "ROLLBACK",
    "SET", "USE", "COPY", "VACUUM", "ANALYZE", "LOCK", "COMMENT", "RENAME",
}

_DIALECTS = {
    "auto": None, "mysql": "mysql", "postgres": "postgres", "postgresql": "postgres",
    "oracle": "oracle", "sqlserver": "tsql", "mssql": "tsql", "hive": "hive",
    "maxcompute": "hive", "odps": "hive", "dws": "postgres", "clickhouse": "clickhouse",
}


def _stmt_type(stmt: exp.Expression) -> str:
    """提取语句类型名（如 SELECT / INSERT / CREATE）。"""
    return type(stmt).__name__.upper()


def _tables_in(stmt: exp.Expression) -> list[str]:
    """提取语句中引用的表名（含 schema.table 完整名与裸表名）。"""
    names: list[str] = []
    for node in stmt.walk():
        if isinstance(node, exp.Table):
            parts = [p for p in (node.catalog, node.db, node.name) if p]
            names.append(".".join(parts))
    return names


def _has_select_star(stmt: exp.Expression) -> bool:
    """检测 SELECT 投影中的 `*`（含 alias 形式 `t.*`）。"""
    for node in stmt.walk():
        if isinstance(node, exp.Star):
            return True
    return False


def _check_single(
    stmt: exp.Expression,
    allowed_tables: Optional[list[str]],
    require_limit: bool,
    violations: list[str],
    warnings: list[str],
    tables_used: set[str],
    stmt_types: list[str],
) -> None:
    stype = _stmt_type(stmt)
    stmt_types.append(stype)

    if stype in _BLOCKED_STMT:
        violations.append(f"禁止非只读语句: {stype}")
    elif stype not in _ALLOWED_STMT:
        violations.append(f"未知/不支持的语句类型: {stype}（fail-closed）")

    tables = _tables_in(stmt)
    tables_used.update(tables)

    if allowed_tables is not None:
        allow = {t.lower() for t in allowed_tables}
        for t in tables:
            t_lower = t.lower()
            bare = t_lower.split(".")[-1]
            if t_lower not in allow and bare not in allow:
                violations.append(f"表 {t} 不在允许访问的白名单内")

    if _has_select_star(stmt):
        violations.append("禁止 SELECT *：请显式列出字段（性能与安全红线）")

    if require_limit and stype in ("SELECT", "WITH"):
        has_limit = any(isinstance(n, exp.Limit) for n in stmt.walk())
        if not has_limit:
            msg = "查询未带 LIMIT，建议注入行数上限防止全表扫描"
            if require_limit:
                violations.append(msg)
            else:
                warnings.append(msg)


def sql_guard_core(
    sql: str,
    engine: str = "auto",
    allowed_tables: Optional[list[str]] = None,
    require_limit: bool = False,
) -> dict:
    """静态校验（同步、无外部依赖，可直接单测）。"""
    if not sql or not str(sql).strip():
        return {"error": "sql 不能为空"}

    dialect = _DIALECTS.get((engine or "auto").strip().lower())
    if dialect is None and engine.lower() != "auto":
        return {"error": f"不支持的数据库引擎: {engine}"}

    violations: list[str] = []
    warnings: list[str] = []
    tables_used: set[str] = set()
    stmt_types: list[str] = []

    try:
        statements = sqlglot.parse(sql, read=dialect)
    except Exception as e:  # noqa: BLE001
        logger.exception("SQL 解析失败")
        return {
            "safe": False, "violations": [f"SQL 解析失败: {e}"], "warnings": [],
            "tables_used": [], "statement_types": [], "statement_count": 0,
        }

    if not statements:
        return {
            "safe": False, "violations": ["SQL 为空或无法解析"], "warnings": [],
            "tables_used": [], "statement_types": [], "statement_count": 0,
        }

    for stmt in statements:
        if stmt is None:
            violations.append("存在无法解析的语句片段")
            continue
        _check_single(stmt, allowed_tables, require_limit, violations, warnings, tables_used, stmt_types)

    return {
        "safe": not violations,
        "violations": violations,
        "warnings": warnings,
        "tables_used": sorted(tables_used),
        "statement_types": stmt_types,
        "statement_count": len(statements),
    }


async def sql_guard(
    sql: str,
    engine: str = "auto",
    allowed_tables: Optional[list[str]] = None,
    require_limit: bool = False,
) -> dict:
    """SQL 只读安全校验（Agent 工具入口）。

    Args:
        sql: 待校验的 SQL（支持分号分隔多语句）。
        engine: 数据库方言（auto/mysql/postgres/oracle/sqlserver/hive/maxcompute/dws/...）。
        allowed_tables: 允许访问的表名白名单（如 ["orders", "public.users"]）。
        require_limit: True 时无 LIMIT 的查询升级为违规；False 时仅警告。

    Returns:
        {safe, violations, warnings, tables_used, statement_types, statement_count}。
    """
    return sql_guard_core(sql, engine, allowed_tables, require_limit)
