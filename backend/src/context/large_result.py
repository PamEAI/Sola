"""大工具结果分级落盘（上下文管理第一阶段）。

借鉴 Claude Code 第一层卸载策略：超过阈值的大工具结果写入磁盘，
上下文/前端只保留轻量引用 + Preview。

- 落盘目录：``{exports_dir}/_context/{session_id}/{uuid}.txt``
  （exports 子目录，复用 ``/api/v2/exports/{path}`` 下载端点，零新增端点）
- ``_extract_generated_files`` 不受影响：大文本在返回结构中已被替换，
  且该目录不参与工具返回结构的产物识别。
- 清理：``tasks/cleanup.py`` 按 ``context_external_retention_days`` 删除过期文件。
"""

import json
import logging
import uuid
from pathlib import Path
from typing import Any, Optional

from src.config import settings

logger = logging.getLogger(__name__)

# 会被识别为大文本并落盘的顶层字段
_LARGE_TEXT_FIELDS = ("text", "content", "markdown", "result_text", "summary")

# 大文本字段替换为的轻量引用结构
_EXTERNAL_KEY = "__external_ref__"
_PREVIEW_KEY = "preview"


def _write_external(session_id: str, content: str) -> str:
    """把大内容写入 exports/_context/{session_id}/，返回下载 URL 相对路径。"""
    root = Path(settings.context_dir) / (session_id or "default")
    root.mkdir(parents=True, exist_ok=True)
    name = f"{uuid.uuid4().hex}.txt"
    path = root / name
    path.write_text(content, encoding="utf-8")
    rel = Path("_context") / (session_id or "default") / name
    return rel.as_posix()


def _external_url(rel_path: str) -> str:
    return f"/api/v2/exports/{rel_path}"


def maybe_externalize_result(
    data: Any, session_id: str = ""
) -> tuple[Any, Optional[dict]]:
    """对工具结果 ``data`` 做分级落盘。

    - 顶层大文本字段（> ``context_large_result_threshold`` 字符）→ 落盘，字段替换为
      ``{"__external_ref__": url, "preview": 前 N 字符}``
    - 整体 JSON 序列化 > ``context_large_json_threshold`` 字符 → 整个结构落盘，
      ``data`` 替换为 ``{"__external_ref__": url, "preview": 前 N 字符, "truncated": true}``
    - 其余情况原样返回

    Returns:
        (new_data, external_ref) — external_ref 为 ``{"url","name","size","preview"}``
        或 None（未落盘）。
    """
    if not isinstance(data, dict):
        return data, None

    threshold = settings.context_large_result_threshold
    json_threshold = settings.context_large_json_threshold
    preview_len = settings.context_preview_length

    def _try_externalize(content: str, name: str) -> Optional[dict]:
        """落盘并返回引用；任何 IO 失败静默降级（返回 None），
        绝不让落盘异常中断工具结果链路（否则 SSE 会整轮报错）。"""
        try:
            rel = _write_external(session_id, content)
        except OSError as e:
            logger.warning(f"大工具结果落盘失败（降级为内联展示）: {e}")
            return None
        return {
            "url": _external_url(rel),
            "name": name,
            "size": len(content.encode("utf-8")),
            "preview": content[:preview_len],
        }

    # ---- 顶层大文本字段 ----
    for key in _LARGE_TEXT_FIELDS:
        value = data.get(key)
        if isinstance(value, str) and len(value) > threshold:
            ref = _try_externalize(value, f"{key}.txt")
            if ref is None:
                return data, None
            new_data = dict(data)
            new_data[key] = {_EXTERNAL_KEY: ref["url"], _PREVIEW_KEY: value[:preview_len]}
            logger.info(
                "大工具结果字段 %s 已落盘（%d 字符）→ %s",
                key,
                len(value),
                ref["url"],
            )
            return new_data, ref

    # ---- 整体过大（含嵌套大文本/大数组）----
    try:
        serialized = json.dumps(data, ensure_ascii=False, default=str)
    except (TypeError, ValueError):
        return data, None
    if len(serialized) > json_threshold:
        ref = _try_externalize(serialized, "result.json")
        if ref is None:
            return data, None
        logger.info(
            "大工具结果整体已落盘（%d 字符）→ %s",
            len(serialized),
            ref["url"],
        )
        return {
            _EXTERNAL_KEY: ref["url"],
            _PREVIEW_KEY: serialized[:preview_len],
            "truncated": True,
        }, ref

    return data, None


def cleanup_expired_context_files() -> int:
    """清理 exports/_context 下超过保留天数的落盘文件，返回删除文件数。"""
    root = Path(settings.context_dir)
    if not root.exists():
        return 0
    import time

    now = time.time()
    max_age = settings.context_external_retention_days * 86400
    removed = 0
    for path in root.rglob("*"):
        if path.is_file():
            try:
                if now - path.stat().st_mtime > max_age:
                    path.unlink(missing_ok=True)
                    removed += 1
            except OSError:
                continue
    if removed:
        logger.info("已清理 %d 个过期上下文落盘文件", removed)
    return removed
