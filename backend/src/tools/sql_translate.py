"""sql_translate —— SQL 跨库方言转换工具（规则引擎优先，LLM 精修为可选兜底）。

核心设计（对齐「03.数据库语句转录」方案）：
1. **解析层**：sqlglot 按源方言解析为 AST（DWS→postgres、MaxCompute→hive 方言近似）。
2. **映射层（确定性规则引擎）**：函数映射（改名 / 结构变换）、标识符转义（sqlglot 原生）、
   TO_CHAR 格式串大小写、`||`→CONCAT、INSERT OVERWRITE 语法修正。
   sqlglot 已原生覆盖的转换（DATEDIFF→EXTRACT 差值、DECODE→CASE、MEDIAN→PERCENTILE_CONT、
   LAST_DAY→月末表达式等）直接信任其输出；本引擎只接管 sqlglot 处理错误或缺失的部分。
3. **校验层**：目标方言可解析校验 + 未覆盖函数检测（源 AST 上的用户函数）+ 语义差异警告。
4. **LLM 精修层（可选，默认关闭）**：`llm_refine=True` 且存在需人工复核项时，
   调用任务路由 `sql-translate` 模型做语义精修；失败自动降级回规则引擎结果。

内置 DWS↔MaxCompute 映射知识来自《华为DWS_MaxCompute_函数映射对照表.md》：
Top 50 函数 + 双向等价实现 + 关键语法差异。
"""

import json
import logging
import re
from typing import Any, Optional

import sqlglot
import sqlglot.expressions as exp

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# 方言别名 → sqlglot 方言
# ---------------------------------------------------------------------------
DIALECT_ALIASES = {
    "dws": "postgres", "gaussdb": "postgres", "gauss": "postgres",
    "postgres": "postgres", "postgresql": "postgres", "pg": "postgres",
    "maxcompute": "hive", "odps": "hive", "mc": "hive",
    "mysql": "mysql", "oracle": "oracle",
    "sqlserver": "tsql", "mssql": "tsql", "sql_server": "tsql",
    "clickhouse": "clickhouse", "starrocks": "starrocks", "doris": "doris",
    "redshift": "redshift", "kingbase": "postgres", "dm": "postgres",
}
DWS_LIKE = {"dws", "gaussdb", "gauss", "postgres", "postgresql", "pg", "kingbase", "dm"}
MC_LIKE = {"maxcompute", "odps", "mc"}

# ---------------------------------------------------------------------------
# 函数名映射（key 一律使用 sqlglot 节点的实际 sql_name() 大写形式）
# ---------------------------------------------------------------------------
# 简单改名（参数个数/顺序不变）
_RENAME = {
    "mc2dws": {
        "POW": "POWER", "LENGTHB": "OCTET_LENGTH", "GETDATE": "CURRENT_TIMESTAMP",
        "UUID": "GEN_RANDOM_UUID", "FROM_UNIXTIME": "TO_TIMESTAMP",
    },
    "dws2mc": {
        "POWER": "POW", "CEILING": "CEIL", "OCTET_LENGTH": "LENGTHB",
        "STRPOS": "INSTR", "TO_TIMESTAMP": "FROM_UNIXTIME",
        "GEN_RANDOM_UUID": "UUID", "NOW": "GETDATE", "CURRENT_TIMESTAMP": "GETDATE",
        "LOCATE": "LOCATE",
    },
}

# 通用安全函数集：未出现在任何映射中也不告警的「同方言通用函数」
_SAFE_FUNCS = {
    "LENGTH", "TRIM", "LTRIM", "RTRIM", "REPLACE", "REVERSE", "CONCAT", "CONCAT_WS",
    "ROUND", "FLOOR", "CEIL", "ABS", "SQRT", "TRUNC", "RANDOM", "RAND",
    "COUNT", "SUM", "AVG", "MAX", "MIN", "STDDEV", "STDDEV_SAMP", "STDDEV_POP",
    "ROW_NUMBER", "RANK", "DENSE_RANK", "LAG", "LEAD", "NTILE", "PERCENTILE_CONT",
    "PERCENTILE_DISC", "COALESCE", "NULLIF", "CAST", "CASE", "GREATEST", "LEAST",
    "DATE", "CURRENT_DATE", "CURRENT_TIMESTAMP", "LOCALTIMESTAMP", "CURRENT_TIME",
    "YEAR", "MONTH", "DAY", "HOUR", "MINUTE", "SECOND", "MEDIAN", "DATEDIFF",
    "DATEADD", "DATETRUNC", "DATE_TRUNC", "LAST_DAY", "DECODE", "SUBSTR", "SUBSTRING",
    "INSTR", "STRPOS", "POSITION", "LOCATE", "SPLIT_PART", "ARRAY_AGG", "COLLECT_LIST",
    "COLLECT_SET", "UNNEST", "EXPLODE", "LATERAL", "TO_CHAR", "TO_DATE", "DATE_FORMAT",
    "UNIX_TIMESTAMP", "FROM_UNIXTIME", "WEEKOFYEAR", "WEEK_OF_YEAR", "UUID",
    "GEN_RANDOM_UUID", "OCTET_LENGTH", "LENGTHB", "POW", "POWER", "CEILING", "GETDATE",
    "NOW", "TO_TIMESTAMP", "STR_TO_UNIX", "ARRAY_UNIQUE_AGG", "REGEXP_REPLACE",
    "REGEXP_EXTRACT", "REGEXP_SUBSTR", "IF", "NVL", "COALESCE", "MAP", "ARRAY", "STRUCT",
    "JSON_EXTRACT", "GET_JSON_OBJECT", "JSONB_EXTRACT_PATH_TEXT", "TO_JSONB", "TO_JSON",
}

# 单位缩写映射
_UNIT_MC_TO_DWS = {"dd": "day", "mm": "month", "yyyy": "year", "hh": "hour", "mi": "minute", "ss": "second"}
_UNIT_DWS_TO_MC = {"day": "dd", "month": "mm", "year": "yyyy", "hour": "hh", "minute": "mi", "second": "ss"}

# TO_CHAR / TO_DATE 格式串大小写映射（MC 小写 ↔ DWS 大写）
_FMT_MC_TO_DWS = [("yyyy", "YYYY"), ("mm", "MM"), ("dd", "DD"), ("hh24", "HH24"), ("hh", "HH24"),
                  ("mi", "MI"), ("ss", "SS"), ("mon", "MON"), ("month", "MONTH")]
_FMT_DWS_TO_MC = [("YYYY", "yyyy"), ("MM", "mm"), ("DD", "dd"), ("HH24", "hh"), ("MI", "mi"),
                  ("SS", "ss"), ("MON", "mon"), ("MONTH", "month")]


def _normalize_db(db: str) -> str:
    return (db or "").strip().lower().replace("_", "").replace("-", "").replace(" ", "")


def _resolve_dialect(db: str) -> tuple[str, str]:
    """返回 (归一化 db, sqlglot 方言)。未知方言抛 ValueError。"""
    key = _normalize_db(db)
    if key not in DIALECT_ALIASES:
        raise ValueError(
            f"不支持的数据库方言: {db}（支持: {', '.join(sorted(set(DIALECT_ALIASES)))}）"
        )
    return key, DIALECT_ALIASES[key]


def _fmt_convert(literal: str, direction: str) -> str:
    table = _FMT_MC_TO_DWS if direction == "mc2dws" else _FMT_DWS_TO_MC
    out = literal
    for src, dst in table:
        out = re.sub(rf"(?<![A-Za-z]){re.escape(src)}(?![A-Za-z])", dst, out)
    return out


class _Ctx:
    def __init__(self, direction: str, strict: bool):
        self.direction = direction
        self.strict = strict
        self.src_dialect: Optional[str] = None
        self.log: list[dict] = []
        self.warnings: list[str] = []
        self.unhandled: list[str] = []

    def log_change(self, ctype: str, fr: str, to: str, detail: str = "") -> None:
        self.log.append({"type": ctype, "from": fr, "to": to, "detail": detail})

    def _sql(self, node: exp.Expression) -> str:
        return node.sql(dialect=self.src_dialect)


def _func_name(node: exp.Expression) -> str:
    """取节点函数名（sqlglot 30 中 Anonymous.sql_name() 返回 ANONYMOUS，须用 this）。"""
    if isinstance(node, exp.Anonymous):
        return str(node.this or "").upper()
    return node.sql_name().upper()


def _rewrite(node: exp.Expression, ctx: _Ctx) -> exp.Expression:
    """自底向上重写 AST：先递归子树，再处理当前节点。"""
    for key in list(node.args.keys()):
        child = node.args.get(key)
        if isinstance(child, exp.Expression):
            node.args[key] = _rewrite(child, ctx)
        elif isinstance(child, list):
            node.args[key] = [
                _rewrite(c, ctx) if isinstance(c, exp.Expression) else c for c in child
            ]

    d = ctx.direction
    if isinstance(node, (exp.Func, exp.Anonymous, exp.Extract)):
        name = _func_name(node)
        handler = _STRUCTURAL.get(d, {}).get(name)
        if handler:
            new_node, detail = handler(node, ctx)
            if new_node is not None:
                ctx.log_change("func", ctx._sql(node), ctx._sql(new_node), detail or f"{name} 结构转换")
                return new_node
        rename_map = _RENAME.get(d, {})
        if name in rename_map and rename_map[name] != name:
            args = list(node.expressions) if isinstance(node, exp.Anonymous) else list(node.expressions)
            new_node = exp.Anonymous(this=rename_map[name], expressions=args)
            ctx.log_change("func_rename", ctx._sql(node), ctx._sql(new_node), f"{name} → {rename_map[name]}")
            return new_node

    # 语法结构：|| 连接（DWS→MC，MaxCompute 不支持 ||）
    if d == "dws2mc" and isinstance(node, exp.DPipe):
        parts: list[exp.Expression] = []
        _flatten_dpipe(node, parts)
        new_node = exp.Concat(expressions=parts)
        ctx.log_change("syntax", ctx._sql(node), ctx._sql(new_node), "|| → CONCAT")
        return new_node

    return node


def _flatten_dpipe(node: exp.DPipe, parts: list[exp.Expression]) -> None:
    if isinstance(node.left, exp.DPipe):
        _flatten_dpipe(node.left, parts)
    else:
        parts.append(node.left)
    if isinstance(node.right, exp.DPipe):
        _flatten_dpipe(node.right, parts)
    else:
        parts.append(node.right)


# ---------------------------------------------------------------------------
# 结构级函数处理器：返回 (新节点 or None, detail)。sqlglot 已原生正确转换的
# （DATEDIFF/DECODE/MEDIAN/LAST_DAY）不在此列，信任其输出。
# ---------------------------------------------------------------------------
def _h_dateadd(node, ctx: _Ctx):
    """MaxCompute DATEADD(dt, delta, 'unit') → DWS dt ± INTERVAL 'n unit'"""
    args = list(node.expressions)
    if len(args) < 3:
        return None, ""
    dt, delta, unit = args[0], args[1], args[2]
    unit_str = _UNIT_MC_TO_DWS.get((unit.name or "").lower()) if isinstance(unit, exp.Literal) else None
    if not unit_str:
        return None, ""
    delta_sql = delta.sql()
    neg = delta_sql.strip().startswith("-")
    num = delta_sql.strip().lstrip("-")
    sign = exp.Sub if neg else exp.Add
    new_node = sign(this=dt, expression=exp.Interval(this=exp.Literal.string(f"{num} {unit_str}")))
    return new_node, "DATEADD → 区间加减"


def _h_datetrunc(node, ctx: _Ctx):
    """MaxCompute DATETRUNC(dt, 'unit') → DWS DATE_TRUNC('unit', dt)"""
    args = list(node.expressions)
    if len(args) < 2:
        return None, ""
    dt, unit = args[0], args[1]
    unit_str = _UNIT_MC_TO_DWS.get(unit.name.lower()) if isinstance(unit, exp.Literal) else "day"
    new_node = exp.DateTrunc(this=dt, unit=exp.Literal.string(unit_str))
    return new_node, "DATETRUNC → DATE_TRUNC"


def _h_datediff(node, ctx: _Ctx):
    """MaxCompute DATEDIFF(end, start[, 'unit']) → DWS DATE_PART('day', end - start)"""
    end, start = node.this, node.expression
    if end is None or start is None:
        return None, ""
    ctx.warnings.append("DATEDIFF 按天差值转换（DATE_PART），非 'dd' 单位需人工复核")
    new_node = exp.Anonymous(
        this="DATE_PART",
        expressions=[exp.Literal.string("day"), exp.Sub(this=end, expression=start)],
    )
    return new_node, "DATEDIFF → DATE_PART 按天差值"


def _h_to_char(node, ctx: _Ctx):
    """TO_CHAR 格式串大小写转换（MC 小写 ↔ DWS 大写），避免 sqlglot 退化成 CAST/丢失格式。"""
    fmt = node.args.get("format")
    if not isinstance(fmt, exp.Literal):
        return None, ""
    new_fmt = _fmt_convert(fmt.name, ctx.direction)
    if new_fmt == fmt.name:
        return None, ""
    new_node = exp.Anonymous(
        this="TO_CHAR", expressions=[node.this, exp.Literal.string(new_fmt)]
    )
    return new_node, f"TO_CHAR 格式串 {fmt.name} → {new_fmt}"


def _h_array_unique_agg(node, ctx: _Ctx):
    """MaxCompute COLLECT_SET(→ARRAY_UNIQUE_AGG) → DWS ARRAY_AGG(DISTINCT expr)"""
    this = node.this
    return exp.ArrayAgg(this=this, distinct=True), "COLLECT_SET → ARRAY_AGG(DISTINCT)"


def _h_array_agg(node, ctx: _Ctx):
    """双向：MC COLLECT_LIST(→ARRAY_AGG) 修复 sqlglot 重复 FILTER bug；DWS ARRAY_AGG(DISTINCT) → MC COLLECT_SET"""
    if ctx.direction == "mc2dws":
        # hive→pg 时 sqlglot 生成 FILTER(WHERE NOT x IS NULL AND NOT x IS NULL) 重复条件，清掉
        return exp.ArrayAgg(this=node.this), "COLLECT_LIST → ARRAY_AGG（清理重复 FILTER）"
    # dws2mc
    this = node.this
    if isinstance(this, exp.Distinct):
        inner = this.expressions[0] if this.expressions else this.this
        return exp.Anonymous(this="COLLECT_SET", expressions=[inner]), "ARRAY_AGG(DISTINCT) → COLLECT_SET"
    return exp.Anonymous(this="COLLECT_LIST", expressions=[this]), "ARRAY_AGG → COLLECT_LIST"


def _h_str_to_unix(node, ctx: _Ctx):
    """MaxCompute UNIX_TIMESTAMP(→STR_TO_UNIX) → DWS EXTRACT(EPOCH FROM dt)"""
    return exp.Extract(this=exp.Var(this="EPOCH"), expression=node.this), "UNIX_TIMESTAMP → EXTRACT(EPOCH)"


def _h_week_of_year(node, ctx: _Ctx):
    """MaxCompute WEEKOFYEAR(→WEEK_OF_YEAR) → DWS EXTRACT(WEEK FROM dt)"""
    return exp.Extract(this=exp.Var(this="WEEK"), expression=node.this), "WEEKOFYEAR → EXTRACT(WEEK)"


def _h_str_position(node, ctx: _Ctx):
    """DWS POSITION(sub IN str)(→STR_POSITION) → MaxCompute INSTR(str, sub)"""
    # sqlglot StrPosition: this=目标串, substr=子串
    return exp.Anonymous(this="INSTR", expressions=[node.this, node.args.get("substr")]), "POSITION → INSTR"


def _h_extract(node, ctx: _Ctx):
    """EXTRACT(field FROM dt) 双向 YEAR/MONTH/DAY/WEEK/EPOCH/DOW。"""
    field = (node.args.get("this") or exp.Var(this="")).name.upper()
    dt = node.expression
    if field == "DOW":
        if ctx.direction == "dws2mc":
            ctx.warnings.append("DOW 语义差异：DWS 0=周日，MaxCompute 无直接等价，请人工复核")
        return None, ""
    if ctx.direction == "dws2mc":
        if field in ("YEAR", "MONTH", "DAY"):
            return exp.Anonymous(this=field, expressions=[dt]), f"EXTRACT({field}) → {field}()"
        if field == "WEEK":
            return exp.Anonymous(this="WEEKOFYEAR", expressions=[dt]), "EXTRACT(WEEK) → WEEKOFYEAR"
        if field == "EPOCH":
            return exp.Anonymous(this="UNIX_TIMESTAMP", expressions=[dt]), "EXTRACT(EPOCH) → UNIX_TIMESTAMP"
    else:
        if field == "WEEK":
            return exp.Extract(this=exp.Var(this="WEEK"), expression=dt), "EXTRACT(WEEK) 保留"
        if field == "EPOCH":
            return exp.Extract(this=exp.Var(this="EPOCH"), expression=dt), "EXTRACT(EPOCH) 保留"
        if field in ("YEAR", "MONTH", "DAY"):
            return exp.Extract(this=exp.Var(this=field), expression=dt), f"EXTRACT({field}) 保留"
    return None, ""


_STRUCTURAL = {
    "mc2dws": {
        "DATEADD": _h_dateadd, "DATETRUNC": _h_datetrunc, "DATEDIFF": _h_datediff,
        "ARRAY_UNIQUE_AGG": _h_array_unique_agg, "ARRAY_AGG": _h_array_agg,
        "STR_TO_UNIX": _h_str_to_unix, "WEEK_OF_YEAR": _h_week_of_year,
        "TO_CHAR": _h_to_char, "TIME_TO_STR": _h_to_char, "EXTRACT": _h_extract,
    },
    "dws2mc": {
        "EXTRACT": _h_extract, "ARRAY_AGG": _h_array_agg,
        "STR_POSITION": _h_str_position, "TIME_TO_STR": _h_to_char,
    },
}


def _collect_unhandled(tree: exp.Expression, ctx: _Ctx) -> None:
    """在源 AST（改写前）上收集用户显式调用的、未覆盖的函数（sqlglot 不认识的都是 Anonymous）。"""
    for node in tree.walk():
        if not isinstance(node, exp.Anonymous):
            continue
        name = str(node.this or "").upper()
        known = (
            name in _SAFE_FUNCS
            or name in _RENAME.get(ctx.direction, {})
            or name in _STRUCTURAL.get(ctx.direction, {})
        )
        if not known:
            ctx.unhandled.append(name)
            ctx.warnings.append(f"未覆盖函数 {name}：未做映射，请人工复核语义等价性")


def _translate_statement(stmt: exp.Expression, src_db: str, dst_db: str, ctx: _Ctx) -> str:
    """单条语句 AST 的规则引擎转换（不经过 .sql() 往返，避免源方言 AST 被提前规范化）。"""
    src_dialect = DIALECT_ALIASES[src_db]
    dst_dialect = DIALECT_ALIASES[dst_db]
    ctx.src_dialect = src_dialect

    _collect_unhandled(stmt, ctx)
    stmt = _rewrite(stmt, ctx)
    out = stmt.sql(dialect=dst_dialect)

    if dst_db in DWS_LIKE:
        out = _replace_ins_overwrite(out, "mc2dws")
    if dst_db in MC_LIKE:
        out = _replace_ins_overwrite(out, "dws2mc")
    return out


def _replace_ins_overwrite(sql: str, direction: str) -> str:
    if direction == "mc2dws":
        return re.sub(r"(?i)\bINSERT\s+OVERWRITE\s+TABLE\b", "INSERT OVERWRITE INTO", sql)
    return re.sub(r"(?i)\bINSERT\s+OVERWRITE\s+INTO\b", "INSERT OVERWRITE TABLE", sql)


def sql_translate_core(
    source_sql: str,
    source_db: str,
    target_db: str,
    strict_mode: bool = True,
) -> dict:
    """规则引擎转换（同步、无外部依赖，可直接单测）。"""
    src_db, src_dialect = _resolve_dialect(source_db)
    dst_db, dst_dialect = _resolve_dialect(target_db)
    same_family = (
        DIALECT_ALIASES[src_db] == DIALECT_ALIASES[dst_db]
        or (src_db in DWS_LIKE and dst_db in DWS_LIKE)
        or (src_db in MC_LIKE and dst_db in MC_LIKE)
    )
    if same_family:
        return {
            "success": True, "target_sql": source_sql, "source_sql": source_sql,
            "source_db": source_db, "target_db": target_db,
            "change_log": [], "warnings": ["源与目标方言相同，无需转换"], "errors": [],
            "needs_manual_review": False, "execution_hints": [],
        }

    if src_db in MC_LIKE and dst_db in DWS_LIKE:
        direction = "mc2dws"
    elif src_db in DWS_LIKE and dst_db in MC_LIKE:
        direction = "dws2mc"
    else:
        direction = "generic"

    ctx = _Ctx(direction=direction, strict=strict_mode)

    statements = sqlglot.parse(source_sql, read=src_dialect) or []
    if not statements:
        return {
            "success": False, "target_sql": source_sql, "source_sql": source_sql,
            "source_db": source_db, "target_db": target_db,
            "change_log": [], "warnings": [], "errors": ["SQL 解析失败或为空"],
            "needs_manual_review": True, "execution_hints": [],
        }

    translated: list[str] = []
    for stmt in statements:
        try:
            translated.append(_translate_statement(stmt, src_db, dst_db, ctx))
        except Exception as e:  # noqa: BLE001
            logger.exception("SQL 转换单条失败")
            ctx.warnings.append(f"单条语句转换失败，原样保留: {e}")
            translated.append(stmt.sql())
            ctx.unhandled.append("parse_error")

    target_sql = ";\n".join(translated)

    # 校验层：目标方言可解析
    errors: list[str] = []
    review_flags: list[str] = []
    try:
        parsed = sqlglot.parse(target_sql, read=dst_dialect)
        if not parsed or any(p is None for p in parsed):
            errors.append("转换结果无法按目标方言解析")
            review_flags.append("目标方言解析失败")
    except Exception as e:  # noqa: BLE001
        errors.append(f"目标方言校验失败: {e}")
        review_flags.append("目标方言解析失败")

    # 语义差异类警告 → 强制人工复核
    semantic_flags = ("DOW 语义", "DATEDIFF", "STDDEV", "CONCAT 为 NULL", "INTERVAL",
                      "事务", "分区", "窗口函数位置", "UNNEST", "GENERATE_SERIES", "全表扫描")
    if any(any(f in w for f in semantic_flags) for w in ctx.warnings):
        review_flags.append("存在语义差异警告")

    if ctx.unhandled:
        review_flags.append(f"存在未覆盖函数: {', '.join(sorted(set(ctx.unhandled)))}")
        if strict_mode:
            errors.append("strict_mode=true：存在未覆盖函数，禁止静默转换，请人工复核")

    needs_review = bool(review_flags) or bool(errors)

    execution_hints: list[str] = []
    if dst_db in MC_LIKE:
        execution_hints.append("MaxCompute 默认禁止全表扫描，必要时先 SET odps.sql.allow.fullscan=true")
    if needs_review:
        execution_hints.append("建议在目标库 EXPLAIN 验证后再执行")

    return {
        "success": not errors,
        "target_sql": target_sql,
        "source_sql": source_sql,
        "source_db": source_db,
        "target_db": target_db,
        "change_log": ctx.log,
        "warnings": ctx.warnings,
        "errors": errors,
        "needs_manual_review": needs_review,
        "execution_hints": execution_hints,
    }


_REFINE_PROMPT = """你是 SQL 跨库方言转换精修助手。给定规则引擎的转换结果，检查其中的语义偏差并修正。

规则：
1. 只修正语义错误，不改变 SQL 的查询意图。
2. 函数映射、标识符转义、语法结构由规则引擎处理，你重点检查：
   - 日期/时间函数语义（INTERVAL、DATEADD、DATEDIFF 单位、格式串大小写）
   - 条件逻辑（DECODE ↔ CASE WHEN 展开是否正确）
   - 字符串连接（|| 与 CONCAT 的 NULL 语义差异）
   - 窗口函数与聚合（PERCENTILE_CONT / MEDIAN、ARRAY_AGG / COLLECT_LIST）
3. 若转换无问题，原样返回 target_sql。
4. 只输出 JSON：{"target_sql": "...", "refined": true|false, "notes": "说明"}"""


async def _llm_refine(
    source_sql: str,
    target_sql: str,
    source_db: str,
    target_db: str,
    warnings: list[str],
) -> Optional[dict]:
    """调用 sql-translate 任务路由模型精修（失败返回 None，由调用方降级）。"""
    from src.tools._model_resolver import get_chat_model_for_task
    from langchain_core.messages import SystemMessage, HumanMessage

    try:
        model = await get_chat_model_for_task("sql-translate", temperature=0.1)
    except Exception:
        model = None
    if model is None:
        return None
    try:
        payload = {
            "source_sql": source_sql, "target_sql": target_sql,
            "source_db": source_db, "target_db": target_db, "warnings": warnings,
        }
        resp = await model.ainvoke([
            SystemMessage(content=_REFINE_PROMPT),
            HumanMessage(content=json.dumps(payload, ensure_ascii=False)),
        ])
        content = resp.content
        data = json.loads(content) if isinstance(content, str) else content
        if isinstance(data, dict) and data.get("target_sql"):
            return data
    except Exception:  # noqa: BLE001
        logger.exception("LLM 精修失败，降级回规则引擎结果")
    return None


async def sql_translate(
    source_sql: str,
    source_db: str,
    target_db: str,
    strict_mode: bool = True,
    llm_refine: bool = False,
) -> dict:
    """SQL 跨库方言转换（Agent 工具入口）。

    Args:
        source_sql: 源方言 SQL（支持分号分隔多语句）。
        source_db: 源数据库方言（dws/maxcompute/postgresql/oracle/sqlserver/mysql/...）。
        target_db: 目标数据库方言。
        strict_mode: True 时遇到未覆盖函数拒绝静默转换；False 时尽力转换并标记复核。
        llm_refine: True 且结果需人工复核时，调用 sql-translate 路由模型做语义精修。

    Returns:
        结构化结果 dict（success/target_sql/change_log/warnings/errors/needs_manual_review）。
    """
    if not source_sql or not str(source_sql).strip():
        return {"error": "source_sql 不能为空"}
    try:
        result = sql_translate_core(source_sql, source_db, target_db, strict_mode)
    except ValueError as e:
        return {"error": str(e)}
    except Exception as e:  # noqa: BLE001
        logger.exception("SQL 转换失败")
        return {"error": f"SQL 转换失败: {e}"}

    if llm_refine and result.get("needs_manual_review"):
        refined = await _llm_refine(
            result["source_sql"], result["target_sql"],
            result["source_db"], result["target_db"], result["warnings"],
        )
        if refined:
            before = result["target_sql"]
            result["target_sql"] = refined.get("target_sql", before)
            result["refined_by_llm"] = True
            result["refine_notes"] = refined.get("notes", "")
            result["needs_manual_review"] = False
            result["change_log"].append({
                "type": "llm_refine", "from": before,
                "to": refined.get("target_sql", before),
                "detail": refined.get("notes", ""),
            })

    return result
