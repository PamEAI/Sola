"""图表生成工具。

将「图表类型 + 数据 JSON」渲染为 PNG 图片，支持折线、柱状、饼图、散点、热力图。
基于 matplotlib/seaborn，自动探测并注册中文字体，避免中文乱码。
"""

import logging
import uuid
from pathlib import Path
from typing import Any, Optional

import matplotlib
matplotlib.use("Agg")  # 无显示环境下必须使用非交互后端

import matplotlib.pyplot as plt
import matplotlib.font_manager as fm

from src.config import settings

logger = logging.getLogger(__name__)

SUPPORTED_TYPES = ("line", "bar", "pie", "scatter", "heatmap")

# 常见中文字体名（按优先级）
_CJK_FONT_NAMES = [
    "Noto Sans CJK SC", "Noto Sans SC", "Source Han Sans SC", "Source Han Sans CN",
    "Microsoft YaHei", "SimHei", "WenQuanYi Micro Hei", "WenQuanYi Zen Hei",
    "PingFang SC", "Hiragino Sans GB", "Droid Sans Fallback", "AR PL UMing CN",
]

# 常见系统中文字体文件路径（按优先级）
_CJK_FONT_PATHS = [
    # Windows
    "C:/Windows/fonts/msyh.ttc",
    "C:/Windows/fonts/simhei.ttf",
    "C:/Windows/fonts/simsun.ttc",
    # Linux (Debian/Ubuntu/Alpine noto-cjk、文泉驿)
    "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/opentype/noto/NotoSansCJKsc-Regular.otf",
    "/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/noto-cjk/NotoSansCJK-Regular.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
    "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc",
    "/usr/share/fonts/wqy-microhei/wqy-microhei.ttc",
    "/usr/share/fonts/truetype/droid/DroidSansFallbackFull.ttf",
]

_cjk_font_ready: Optional[bool] = None  # 进程内缓存字体初始化结果


def _setup_cjk_font() -> Optional[str]:
    """配置 matplotlib 中文字体，返回警告信息（无警告返回 None）。"""
    global _cjk_font_ready
    if _cjk_font_ready is not None:
        return None if _cjk_font_ready else "未找到中文字体，中文可能显示为方块"

    # 1. 已在 matplotlib 注册的字体中查找
    registered = {f.name for f in fm.fontManager.ttflist}
    for name in _CJK_FONT_NAMES:
        if name in registered:
            plt.rcParams["font.sans-serif"] = [name, "DejaVu Sans"]
            plt.rcParams["axes.unicode_minus"] = False
            _cjk_font_ready = True
            logger.info(f"使用已注册中文字体: {name}")
            return None

    # 2. 按系统路径注册字体文件
    for path in _CJK_FONT_PATHS:
        p = Path(path)
        if not p.exists():
            continue
        try:
            fm.fontManager.addfont(str(p))
            font_name = fm.FontProperties(fname=str(p)).get_name()
            plt.rcParams["font.sans-serif"] = [font_name, "DejaVu Sans"]
            plt.rcParams["axes.unicode_minus"] = False
            _cjk_font_ready = True
            logger.info(f"注册系统中文字体: {font_name} ({path})")
            return None
        except Exception as e:
            logger.warning(f"注册字体失败 {path}: {e}")

    _cjk_font_ready = False
    return "未找到中文字体（Noto Sans CJK / Microsoft YaHei / 文泉驿等），中文可能显示为方块；Linux 容器可安装 fonts-noto-cjk"


def chart_generate(
    chart_type: str,
    data: dict,
    title: str = None,
    x_label: str = None,
    y_label: str = None,
    output_filename: str = None,
    width: float = 10,
    height: float = 6,
) -> dict[str, Any]:
    """生成图表 PNG。

    Args:
        chart_type: 图表类型：line/bar/pie/scatter/heatmap。
        data: 数据 JSON。line/bar/scatter: {"x": [...], "series": [{"name": ..., "y": [...]}]}；
              pie: {"labels": [...], "values": [...]}；
              heatmap: {"x_labels": [...], "y_labels": [...], "matrix": [[...]]}。
        title: 图表标题。
        x_label: X 轴标签。
        y_label: Y 轴标签。
        output_filename: 输出文件名（不含路径，缺省自动生成）。
        width: 图宽（英寸），默认 10。
        height: 图高（英寸），默认 6。

    Returns:
        {"file_path": ..., "chart_type": ..., "points": N, "warnings": [...]}
    """
    warnings: list[str] = []

    font_warning = _setup_cjk_font()
    if font_warning:
        warnings.append(font_warning)

    if chart_type not in SUPPORTED_TYPES:
        return {"error": f"不支持的图表类型: {chart_type}，支持: {', '.join(SUPPORTED_TYPES)}"}
    if not isinstance(data, dict):
        return {"error": "data 必须是 JSON 对象"}

    try:
        fig, ax = plt.subplots(figsize=(float(width), float(height)))
        points = 0

        if chart_type in ("line", "bar", "scatter"):
            x = data.get("x")
            series = data.get("series")
            if not x or not isinstance(x, list):
                return {"error": "line/bar/scatter 需要 data.x（数组）"}
            if not series or not isinstance(series, list):
                return {"error": "line/bar/scatter 需要 data.series（数组，元素含 name 与 y）"}

            n = len(x)
            group_count = len(series)
            for i, s in enumerate(series):
                y = s.get("y")
                if not isinstance(y, list) or len(y) != n:
                    return {"error": f"系列 {s.get('name', i)} 的 y 长度必须等于 x 长度 {n}"}
                name = str(s.get("name", f"系列{i + 1}"))
                points += n
                if chart_type == "line":
                    ax.plot(x, y, marker="o", label=name)
                elif chart_type == "scatter":
                    ax.scatter(x, y, label=name)
                else:  # bar：多系列时分组错开
                    import numpy as np
                    idx = np.arange(n)
                    bar_w = 0.8 / max(group_count, 1)
                    offset = (i - (group_count - 1) / 2) * bar_w
                    ax.bar(idx + offset, y, width=bar_w, label=name)

            if chart_type == "bar":
                import numpy as np
                ax.set_xticks(np.arange(n))
                ax.set_xticklabels([str(v) for v in x])
            if group_count > 1 or chart_type != "bar":
                ax.legend()
            if chart_type == "bar" and group_count == 1:
                pass

        elif chart_type == "pie":
            labels = data.get("labels")
            values = data.get("values")
            if not labels or not values or len(labels) != len(values):
                return {"error": "pie 需要 data.labels 与 data.values，且长度一致"}
            points = len(values)
            ax.pie(values, labels=[str(v) for v in labels], autopct="%1.1f%%", startangle=90)
            ax.axis("equal")

        else:  # heatmap
            import numpy as np
            import seaborn as sns

            matrix = data.get("matrix")
            if not matrix or not isinstance(matrix, list):
                return {"error": "heatmap 需要 data.matrix（二维数组）"}
            arr = np.array(matrix, dtype=float)
            points = int(arr.size)
            x_labels = [str(v) for v in data.get("x_labels") or range(arr.shape[1])]
            y_labels = [str(v) for v in data.get("y_labels") or range(arr.shape[0])]
            sns.heatmap(arr, annot=True, fmt=".2g", cmap="YlGnBu",
                        xticklabels=x_labels, yticklabels=y_labels, ax=ax)

        if title:
            ax.set_title(title)
        if x_label:
            ax.set_xlabel(x_label)
        if y_label:
            ax.set_ylabel(y_label)

        fig.tight_layout()

        # 输出路径
        safe_name = Path(output_filename).name if output_filename else f"chart_{uuid.uuid4().hex[:8]}.png"
        if not safe_name.lower().endswith(".png"):
            safe_name += ".png"
        out_path = Path(settings.exports_dir).resolve() / safe_name
        out_path.parent.mkdir(parents=True, exist_ok=True)

        fig.savefig(out_path, dpi=150, bbox_inches="tight")
        plt.close(fig)

        return {
            "file_path": str(out_path),
            "chart_type": chart_type,
            "points": points,
            "warnings": warnings,
        }

    except Exception as e:
        logger.exception("图表生成失败")
        plt.close("all")
        return {"error": f"图表生成失败: {e}"}
