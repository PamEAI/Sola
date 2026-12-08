"""数据分析统计工具集（data-analysis 技能包本地化，2026-08-10）。

对齐 data-analysis 技能（SKILL.md）的方法选型表，提供可靠的数值计算：
LLM 负责分析判断与解读（Prompt 工具 `data_analysis`），本模块保证统计量正确性。

包含 4 个独立通用工具：
- stats_hypothesis_test  假设检验（t/Mann-Whitney/ANOVA/Kruskal/卡方/Fisher/配对）
- cohort_funnel_analysis 队列留存矩阵 + 漏斗转化率
- anomaly_detect         异常检测（zscore / IQR / 可选 Isolation Forest）
- time_series_breakdown  时间序列分解（移动平均 / 趋势 / YoY / 季节性）

依赖：numpy / pandas / scipy（isolation_forest 方法需 scikit-learn，缺失时降级提示）。
"""
from __future__ import annotations

import math
import os
from pathlib import Path
from typing import Any, Optional

import numpy as np
from scipy import stats as sp_stats

from src.config import settings

# ──────────────────────────────────────────────────────────────────────────
# 公共：白名单文件读取
# ──────────────────────────────────────────────────────────────────────────


def _read_tabular(file_path: str) -> "Any":
    """读取 csv/xlsx 表格，路径须在白名单目录内（agent-uploads / workspace / exports / ALLOWED_LOCAL_DIRS）。

    Args:
        file_path: csv 或 xlsx 文件路径

    Returns:
        pandas.DataFrame

    Raises:
        ValueError: 路径越界或扩展名不支持
    """
    import pandas as pd

    p = Path(file_path).resolve()
    allowed_dirs: list[str] = [
        str(Path(settings.agent_uploads_dir).resolve()),
        str(Path(settings.workspace_dir).resolve()),
        str(Path(settings.exports_dir).resolve()),
    ]
    extra = [
        d.strip()
        for d in (settings.allowed_local_dirs.split(",") if settings.allowed_local_dirs else [])
        if d.strip()
    ]
    allowed_dirs += [str(Path(d).resolve()) for d in extra]

    if not any(str(p).startswith(d + os.sep) or str(p) == d for d in allowed_dirs):
        raise ValueError(f"文件路径不在允许的白名单目录内: {file_path}")

    suffix = p.suffix.lower()
    if suffix == ".csv":
        return pd.read_csv(p)
    if suffix in (".xlsx", ".xls"):
        return pd.read_excel(p)
    raise ValueError(f"不支持的文件类型 {suffix}，仅支持 csv/xlsx")


def _pick_values(*candidates: Optional[Any]) -> Optional[Any]:
    """取第一个非 None 值。"""
    for c in candidates:
        if c is not None:
            return c
    return None


def _num_list(values: Any, name: str = "数据") -> list[float]:
    """把输入规范为 float 列表。"""
    if values is None:
        raise ValueError(f"{name} 不能为空")
    if isinstance(values, (int, float)):
        values = [values]
    out = []
    for v in values:
        try:
            out.append(float(v))
        except (TypeError, ValueError):
            raise ValueError(f"{name} 包含非数值元素: {v!r}")
    return out


def _groups_from_file(
    file_path: str, value_column: str, group_column: str
) -> dict[str, list[float]]:
    """从表格文件按分组列拆分数值列。"""
    df = _read_tabular(file_path)
    for col in (value_column, group_column):
        if col not in df.columns:
            raise ValueError(f"列不存在: {col}（现有列: {list(df.columns)}）")
    groups: dict[str, list[float]] = {}
    for g, sub in df.groupby(group_column):
        vals = sub[value_column].dropna().tolist()
        if vals:
            groups[str(g)] = [float(v) for v in vals]
    if len(groups) < 1:
        raise ValueError("分组后没有可用数据")
    return groups


def _p_significant(p_value: float, alpha: float) -> bool:
    return bool(p_value < alpha)


def _round3(x: float) -> float:
    return round(float(x), 3)


# ──────────────────────────────────────────────────────────────────────────
# 1. 假设检验
# ──────────────────────────────────────────────────────────────────────────


async def stats_hypothesis_test(
    group_a: Optional[list[float]] = None,
    group_b: Optional[list[float]] = None,
    groups: Optional[list[list[float]]] = None,
    paired: Optional[list[list[float]]] = None,
    test_type: str = "auto",
    contingency: Optional[list[list[int]]] = None,
    alpha: float = 0.05,
    file_path: Optional[str] = None,
    value_column: Optional[str] = None,
    group_column: Optional[str] = None,
) -> dict:
    """执行假设检验：判断两组或多组差异是否显著。

    支持连续数据（t 检验 / Mann-Whitney / ANOVA / Kruskal-Wallis / 配对检验）
    与分类数据（卡方 / Fisher 精确检验）。

    Args:
        group_a: 第一组连续数值（与 group_b 或 groups 二选一）
        group_b: 第二组连续数值
        groups: 三组及以上连续数值（ANOVA / Kruskal-Wallis）
        paired: 配对的两组等长数值 [组1, 组2]（配对 t / Wilcoxon）
        test_type: auto/ttest/mannwhitney/anova/kruskal/chi2/fisher/paired_ttest/wilcoxon
        contingency: 2×N 列联表（卡方 / Fisher，行列都需 ≥1）
        alpha: 显著性水平（默认 0.05）
        file_path: csv/xlsx 文件路径（与 value_column + group_column 配合）
        value_column: 数值列名
        group_column: 分组列名

    Returns:
        {test, n, p_value, effect_size, effect_size_name, ci, significant,
         method_note, interpretation}
    """
    test_type = (test_type or "auto").lower().strip()
    alpha = float(alpha or 0.05)

    # 数据来源：文件 → 分组
    if file_path:
        if not value_column or not group_column:
            raise ValueError("使用文件时须同时提供 value_column 与 group_column")
        g = _groups_from_file(file_path, value_column, group_column)
        keys = list(g.keys())
        if len(keys) == 1:
            group_a = g[keys[0]]
        elif len(keys) == 2:
            group_a, group_b = g[keys[0]], g[keys[1]]
        else:
            groups = list(g.values())

    # 数据来源：直接数组
    a = _num_list(group_a, "group_a") if group_a is not None else None
    b = _num_list(group_b, "group_b") if group_b is not None else None
    gs = [_num_list(x, "groups 元素") for x in groups] if groups else []
    pd_ = [_num_list(x, "paired 元素") for x in paired] if paired else []

    # ── 分类检验（列联表）──
    if contingency is not None or test_type in ("chi2", "fisher"):
        table = np.array(contingency, dtype=float) if contingency is not None else None
        if table is None:
            raise ValueError("chi2/fisher 需要提供 contingency 列联表")
        if table.ndim != 2 or table.shape[0] < 2 or table.shape[1] < 2:
            raise ValueError("列联表须为 2 维且行列 ≥2")
        if np.any(table < 0):
            raise ValueError("列联表不能含负数")

        use_fisher = test_type == "fisher" or (test_type == "auto" and table.size <= 4 and np.any(table < 10))
        if use_fisher:
            if table.shape != (2, 2):
                raise ValueError("Fisher 精确检验仅支持 2×2 列联表")
            odds, p_value = sp_stats.fisher_exact(table.astype(int))
            effect = odds if odds is not None else float("nan")
            effect_name = "odds ratio"
            test = "fisher_exact"
            ci: Optional[list[float]] = None
            if odds and odds > 0:
                se = math.sqrt(sum(1.0 / x for x in table.reshape(-1) if x > 0))
                ci = [_round3(math.exp(math.log(odds) - 1.96 * se)),
                      _round3(math.exp(math.log(odds) + 1.96 * se))]
        else:
            chi2, p_value, dof, _ = sp_stats.chi2_contingency(table)
            n_total = float(table.sum())
            effect = float(math.sqrt(chi2 / (n_total * (min(table.shape) - 1)))) if n_total > 0 else float("nan")
            effect_name = "Cramér's V"
            test = "chi2_contingency"
            ci = None
        return {
            "test": test,
            "n": int(np.sum(table)),
            "p_value": _round3(float(p_value)),
            "effect_size": _round3(effect),
            "effect_size_name": effect_name,
            "ci": ci,
            "significant": _p_significant(float(p_value), alpha),
            "method_note": f"显著性水平 α={alpha}",
            "interpretation": (
                "差异显著（拒绝原假设）" if _p_significant(float(p_value), alpha)
                else "无足够证据拒绝原假设"
            ),
        }

    # ── 配对检验 ──
    if test_type in ("paired_ttest", "wilcoxon") or (test_type == "auto" and pd_):
        if len(pd_) != 2 or len(pd_[0]) != len(pd_[1]):
            raise ValueError("paired 需要两组等长数据")
        if test_type == "wilcoxon" or (test_type == "auto" and not _is_normal(pd_[0] - np.array(pd_[1]))):
            stat, p_value = sp_stats.wilcoxon(pd_[0], pd_[1])
            test = "wilcoxon"
        else:
            stat, p_value = sp_stats.ttest_rel(pd_[0], pd_[1])
            test = "paired_ttest"
        diff = np.array(pd_[1]) - np.array(pd_[0])
        d = float(diff.mean())
        sd = float(diff.std(ddof=1)) if len(diff) > 1 else 0.0
        dz = d / sd if sd > 0 else float("nan")
        se = sd / math.sqrt(len(diff)) if len(diff) > 0 else float("nan")
        ci = None
        if se == se and sd > 0:
            tcrit = sp_stats.t.ppf(1 - alpha / 2, df=len(diff) - 1)
            ci = [_round3(d - tcrit * se), _round3(d + tcrit * se)]
        return {
            "test": test,
            "n": len(diff),
            "p_value": _round3(float(p_value)),
            "effect_size": _round3(dz),
            "effect_size_name": "Cohen's dz",
            "ci": ci,
            "significant": _p_significant(float(p_value), alpha),
            "method_note": f"配对前后均值差 {_round3(d)}；α={alpha}",
            "interpretation": (
                "配对差异显著" if _p_significant(float(p_value), alpha)
                else "配对差异不显著"
            ),
        }

    # ── 多组（ANOVA / Kruskal）──
    if len(gs) >= 3 or test_type in ("anova", "kruskal"):
        if len(gs) < 2:
            raise ValueError("ANOVA/Kruskal 需要 ≥2 组数据")
        if test_type == "kruskal" or (test_type == "auto" and any(len(g) < 30 for g in gs)):
            stat, p_value = sp_stats.kruskal(*gs)
            test = "kruskal_wallis"
            effect = None
            effect_name = "（Kruskal 无标准效应量，可用 Epsilon²）"
        else:
            stat, p_value = sp_stats.f_oneway(*gs)
            test = "anova"
            # eta²
            allv = np.concatenate(gs)
            grand = float(allv.mean())
            ss_between = sum(len(g) * (float(np.mean(g)) - grand) ** 2 for g in gs)
            ss_total = float(((allv - grand) ** 2).sum())
            effect = ss_between / ss_total if ss_total > 0 else float("nan")
            effect_name = "eta²"
        return {
            "test": test,
            "n": int(sum(len(g) for g in gs)),
            "p_value": _round3(float(p_value)),
            "effect_size": _round3(effect) if effect is not None else None,
            "effect_size_name": effect_name,
            "ci": None,
            "significant": _p_significant(float(p_value), alpha),
            "method_note": f"组数 {len(gs)}；α={alpha}",
            "interpretation": (
                "组间差异显著" if _p_significant(float(p_value), alpha)
                else "组间差异不显著"
            ),
        }

    # ── 两组连续 ──
    if a is None or b is None:
        raise ValueError("两组比较需要 group_a 与 group_b（或文件分组 ≥2 组）")
    if test_type == "mannwhitney" or (test_type == "auto" and (not _is_normal(a) or not _is_normal(b))):
        stat, p_value = sp_stats.mannwhitneyu(a, b, alternative="two-sided")
        test = "mannwhitney_u"
        effect = None
        effect_name = "（Mann-Whitney 无标准效应量，可用共同语言效应量）"
    else:
        stat, p_value = sp_stats.ttest_ind(a, b, equal_var=False)
        test = "welch_ttest"
        # Cohen's d
        na, nb = len(a), len(b)
        sp_ = math.sqrt(((na - 1) * np.var(a, ddof=1) + (nb - 1) * np.var(b, ddof=1)) / (na + nb - 2)) if na + nb > 2 else 0.0
        effect = (float(np.mean(a)) - float(np.mean(b))) / sp_ if sp_ > 0 else float("nan")
        effect_name = "Cohen's d"
    # 均值差 CI（Welch 近似）
    mean_diff = float(np.mean(a)) - float(np.mean(b))
    se_diff = math.sqrt(np.var(a, ddof=1) / len(a) + np.var(b, ddof=1) / len(b)) if len(a) > 1 and len(b) > 1 else 0.0
    ci = None
    if se_diff > 0:
        df_w = _welch_df(a, b)
        tcrit = sp_stats.t.ppf(1 - alpha / 2, df=df_w)
        ci = [_round3(mean_diff - tcrit * se_diff), _round3(mean_diff + tcrit * se_diff)]
    return {
        "test": test,
        "n": len(a) + len(b),
        "p_value": _round3(float(p_value)),
        "effect_size": _round3(effect) if effect is not None else None,
        "effect_size_name": effect_name,
        "ci": ci,
        "significant": _p_significant(float(p_value), alpha),
        "method_note": f"组A n={len(a)} 均值 {_round3(float(np.mean(a)))}；组B n={len(b)} 均值 {_round3(float(np.mean(b)))}；α={alpha}",
        "interpretation": (
            "两组差异显著" if _p_significant(float(p_value), alpha)
            else "两组差异不显著"
        ),
    }


def _is_normal(values: list[float], alpha: float = 0.05) -> bool:
    """Shapiro-Wilk 正态性检验（小样本近似）。"""
    if len(values) < 3:
        return True
    try:
        _, p = sp_stats.shapiro(values)
        return float(p) > alpha
    except Exception:
        return True


def _welch_df(a: list[float], b: list[float]) -> float:
    """Welch-Satterthwaite 自由度。"""
    va = float(np.var(a, ddof=1))
    vb = float(np.var(b, ddof=1))
    na, nb = len(a), len(b)
    if va == 0 and vb == 0:
        return float(na + nb - 2)
    denom = (va / na) ** 2 / (na - 1) + (vb / nb) ** 2 / (nb - 1)
    if denom <= 0:
        return float(na + nb - 2)
    return (va / na + vb / nb) ** 2 / denom


# ──────────────────────────────────────────────────────────────────────────
# 2. 队列留存 + 漏斗
# ──────────────────────────────────────────────────────────────────────────


async def cohort_funnel_analysis(
    events: Optional[list[dict]] = None,
    file_path: Optional[str] = None,
    cohort_unit: str = "week",
    retention_windows: Optional[list[int]] = None,
    funnel_stages: Optional[list[str]] = None,
) -> dict:
    """队列留存矩阵 + 漏斗转化率分析。

    Args:
        events: 事件列表 [{user_id, event, date}]（date 为 YYYY-MM-DD）
        file_path: csv/xlsx 文件路径（列：user_id, event, date）
        cohort_unit: 队列分桶单位 day/week/month
        retention_windows: 留存窗口（天），如 [1, 7, 30]
        funnel_stages: 漏斗阶段（事件名顺序），如 ["visit", "signup", "purchase"]

    Returns:
        {cohorts, retention_matrix, funnel, summary}
    """
    import pandas as pd

    if file_path:
        df = _read_tabular(file_path)
        for col in ("user_id", "event", "date"):
            if col not in df.columns:
                raise ValueError(f"列不存在: {col}（现有列: {list(df.columns)}）")
        records = df[["user_id", "event", "date"]].dropna().to_dict("records")
    else:
        records = events or []

    if not records:
        raise ValueError("events 或 file_path 不能同时为空")

    norm = []
    for r in records:
        try:
            uid = str(r.get("user_id"))
            ev = str(r.get("event"))
            dt = pd.Timestamp(r.get("date"))
        except Exception:
            continue
        norm.append({"user_id": uid, "event": ev, "date": dt})

    if not norm:
        raise ValueError("没有可解析的事件记录")

    df = pd.DataFrame(norm)
    windows = retention_windows or [1, 7, 30]
    first = df.groupby("user_id")["date"].min()
    unit_map = {"day": "D", "week": "W", "month": "M"}
    bucket = unit_map.get(cohort_unit, "W")

    def _bucket(d: pd.Timestamp) -> str:
        if bucket == "D":
            return d.strftime("%Y-%m-%d")
        if bucket == "W":
            iso = d.isocalendar()
            return f"{iso.year}-W{iso.week:02d}"
        return d.strftime("%Y-%m")

    df["cohort"] = df["user_id"].map(first).map(_bucket)
    df["day"] = (df["date"] - df["user_id"].map(first)).dt.days

    cohorts: list[dict] = []
    matrix: list[dict] = []
    for cname, sub in df.groupby("cohort"):
        size = int(sub["user_id"].nunique())
        ret: dict[str, float] = {}
        for w in windows:
            # 留存 = 队列起点之后（day>0）且窗口内活跃的用户比例，排除起点事件本身
            active = sub[(sub["day"] > 0) & (sub["day"] <= w)]["user_id"].nunique()
            ret[f"d{w}"] = round(active / size, 4) if size else 0.0
        matrix.append({"cohort": str(cname), "size": size, "retention": ret})
    matrix.sort(key=lambda x: x["cohort"])

    funnel: dict = {"stages": [], "counts": [], "conversion": [], "dropoff": []}
    if funnel_stages:
        for i, stage in enumerate(funnel_stages):
            cnt = int(df[df["event"] == stage]["user_id"].nunique())
            funnel["stages"].append(stage)
            funnel["counts"].append(cnt)
            base = funnel["counts"][0] or 1
            funnel["conversion"].append(round(cnt / base, 4))
            if i > 0:
                prev = funnel["counts"][i - 1] or 1
                funnel["dropoff"].append(round(1 - cnt / prev, 4))
            else:
                funnel["dropoff"].append(0.0)

    return {
        "cohort_unit": cohort_unit,
        "cohorts": matrix,
        "retention_matrix": matrix,
        "funnel": funnel,
        "summary": (
            f"{len(matrix)} 个队列（{cohort_unit}）；漏斗阶段 {len(funnel_stages or [])} 个；"
            "留存与转化率均为 0~1 比例，解读时注意队列规模差异（小队列噪声大）"
        ),
    }


# ──────────────────────────────────────────────────────────────────────────
# 3. 异常检测
# ──────────────────────────────────────────────────────────────────────────


async def anomaly_detect(
    values: Optional[list[float]] = None,
    dates: Optional[list[str]] = None,
    method: str = "iqr",
    threshold: float = 2.0,
    file_path: Optional[str] = None,
    value_column: Optional[str] = None,
    date_column: Optional[str] = None,
) -> dict:
    """异常检测：统计阈值（zscore / IQR）或孤立森林。

    Args:
        values: 数值序列
        dates: 与 values 等长的日期标签（YYYY-MM-DD，可选，用于上下文）
        method: zscore / iqr / isolation_forest
        threshold: zscore 阈值（默认 2.0）或 IQR 倍数（默认 2.0）
        file_path: csv/xlsx 文件路径（配合 value_column / date_column）
        value_column: 数值列名
        date_column: 日期列名

    Returns:
        {method, n, flagged, count, summary}
    """
    method = (method or "iqr").lower().strip()
    threshold = float(threshold or 2.0)

    labels: list[str] = []
    if file_path:
        if not value_column:
            raise ValueError("使用文件时须提供 value_column")
        df = _read_tabular(file_path)
        if value_column not in df.columns:
            raise ValueError(f"列不存在: {value_column}（现有列: {list(df.columns)}）")
        vals = df[value_column].dropna().tolist()
        if date_column and date_column in df.columns:
            labels = [str(x) for x in df.loc[df[value_column].notna(), date_column].tolist()]
    else:
        vals = values or []
        labels = list(dates or [])

    series = _num_list(vals, "values")
    if len(series) < 3:
        raise ValueError("异常检测至少需要 3 个数值")
    if labels and len(labels) != len(series):
        labels = labels[: len(series)]

    arr = np.array(series, dtype=float)

    if method == "zscore":
        mu, sd = float(arr.mean()), float(arr.std(ddof=1))
        scores = (arr - mu) / sd if sd > 0 else np.zeros_like(arr)
        flag_mask = np.abs(scores) > threshold
        score_name = "z-score"
    elif method == "isolation_forest":
        try:
            from sklearn.ensemble import IsolationForest
        except ImportError:
            return {
                "method": "isolation_forest",
                "n": len(series),
                "flagged": [],
                "count": 0,
                "error": "isolation_forest 需要 scikit-learn，当前环境未安装；请改用 zscore 或 iqr",
                "summary": "Isolation Forest 不可用（缺 scikit-learn）",
            }
        model = IsolationForest(contamination="auto", random_state=42)
        x = arr.reshape(-1, 1)
        model.fit(x)
        pred = model.predict(x)  # 1=正常 -1=异常
        flag_mask = pred == -1
        scores = -model.score_samples(x)
        score_name = "anomaly_score"
    else:  # iqr
        q1, q3 = np.percentile(arr, [25, 75])
        iqr = q3 - q1
        lower, upper = q1 - threshold * iqr, q3 + threshold * iqr
        flag_mask = (arr < lower) | (arr > upper)
        scores = np.abs(arr - (q1 + q3) / 2)
        score_name = "距中位数距离"

    idx = np.where(flag_mask)[0]
    flagged: list[dict] = []
    for i in idx:
        entry: dict = {
            "index": int(i),
            "value": _round3(float(arr[i])),
            "score": _round3(float(scores[i])),
        }
        if labels:
            entry["date"] = labels[int(i)]
        # 严重度：相对均值的偏离
        mu = float(arr.mean())
        sd = float(arr.std(ddof=1)) or 1.0
        z = abs(arr[i] - mu) / sd
        entry["severity"] = "high" if z > 3 else ("medium" if z > threshold else "low")
        flagged.append(entry)

    return {
        "method": method,
        "n": len(series),
        "flagged": flagged,
        "count": len(flagged),
        "score_name": score_name,
        "threshold": threshold,
        "summary": (
            f"{method} 检出 {len(flagged)}/{len(series)} 个异常点"
            + ("；注意季节性/趋势会让静态阈值误报（参考 time_series_breakdown）" if len(flagged) else "")
        ),
    }


# ──────────────────────────────────────────────────────────────────────────
# 4. 时间序列分解
# ──────────────────────────────────────────────────────────────────────────


async def time_series_breakdown(
    values: Optional[list[float]] = None,
    dates: Optional[list[str]] = None,
    window: int = 7,
    file_path: Optional[str] = None,
    value_column: Optional[str] = None,
    date_column: Optional[str] = None,
) -> dict:
    """时间序列分解：移动平均 / 趋势 / YoY / 季节性模式。

    Args:
        values: 数值序列（按时间顺序）
        dates: 与 values 等长的日期标签（YYYY-MM-DD，YoY 与季节性需要）
        window: 移动平均窗口（默认 7）
        file_path: csv/xlsx 文件路径（配合 value_column / date_column）
        value_column: 数值列名
        date_column: 日期列名

    Returns:
        {n, moving_average, trend_direction, trend_slope, seasonality, yoy, summary}
    """
    import pandas as pd

    window = int(window or 7)

    if file_path:
        if not value_column:
            raise ValueError("使用文件时须提供 value_column")
        df = _read_tabular(file_path)
        if value_column not in df.columns:
            raise ValueError(f"列不存在: {value_column}（现有列: {list(df.columns)}）")
        vals = df[value_column].dropna().tolist()
        date_series: list[str] = []
        if date_column and date_column in df.columns:
            date_series = [str(x) for x in df.loc[df[value_column].notna(), date_column].tolist()]
    else:
        vals = values or []
        date_series = list(dates or [])

    series = _num_list(vals, "values")
    if len(series) < 2:
        raise ValueError("时间序列至少需要 2 个数值")
    if date_series and len(date_series) != len(series):
        date_series = date_series[: len(series)]

    arr = np.array(series, dtype=float)
    n = len(arr)

    # 移动平均
    ma: list[float] = []
    for i in range(n):
        lo = max(0, i - window // 2)
        hi = min(n, i + window // 2 + 1)
        ma.append(float(arr[lo:hi].mean()))
    ma_clean = [round(x, 3) for x in ma]

    # 趋势（线性拟合斜率 = 每步平均变化）
    x = np.arange(n, dtype=float)
    slope, intercept = np.polyfit(x, arr, 1)
    trend_direction = "上升" if slope > 0 else ("下降" if slope < 0 else "持平")

    # 季节性：按星期均值（若日期可解析）
    seasonality: dict = {"pattern": "无可用日期，未检测", "strength": 0.0}
    dow_map: dict[str, list[float]] = {}
    if len(date_series) == n:
        for i, ds in enumerate(date_series):
            try:
                dt = pd.Timestamp(ds)
            except Exception:
                continue
            key = ["周一", "周二", "周三", "周四", "周五", "周六", "周日"][dt.dayofweek]
            dow_map.setdefault(key, []).append(float(arr[i]))
        if dow_map:
            overall = float(arr.mean()) or 1.0
            diffs = [abs(float(np.mean(v)) - overall) for v in dow_map.values()]
            strength = round(float(np.max(diffs)) / overall, 4) if overall else 0.0
            seasonality = {
                "pattern": ", ".join(f"{k}均值{_round3(float(np.mean(v)))}" for k, v in sorted(dow_map.items())),
                "strength": strength,
            }

    # YoY（与 365 天前比较，取最近可配对点）
    yoy: dict = {"comparable": False, "latest_change": None}
    if len(date_series) == n:
        ts = pd.to_datetime(pd.Series(date_series))
        try:
            vals_s = pd.Series(series, index=ts)
            cur = vals_s.iloc[-1]
            target = cur - pd.Timedelta(days=365)
            # 找最接近 target 且不晚于它的点
            cand = vals_s[vals_s.index <= target]
            if len(cand):
                base = cand.iloc[-1]
                if base > 0:
                    yoy = {
                        "comparable": True,
                        "latest_change": round(float((cur - base) / base), 4),
                        "current": _round3(float(cur)),
                        "year_ago": _round3(float(base)),
                    }
        except Exception:
            pass

    return {
        "n": n,
        "moving_average": ma_clean,
        "trend_direction": trend_direction,
        "trend_slope": _round3(float(slope)),
        "seasonality": seasonality,
        "yoy": yoy,
        "summary": (
            f"趋势{trend_direction}（每步斜率 {_round3(float(slope))}）；"
            f"季节性强度 {seasonality['strength']}；"
            + (f"YoY 变化 {_round3(yoy['latest_change'] * 100)}%" if yoy["comparable"] else "无 YoY 对比")
        ),
    }
