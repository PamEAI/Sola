"""工具调用超时卸载（2026-08-18，借鉴 Claude Code 工具不可用降级）。

场景：Agent 调用某个工具后长时间（默认 60s）无响应——可能模型端点挂了、
工具内部死锁、批处理卡死。此时不应让模型每轮都重试同一个坏工具，而是：
1. 把该工具记入本会话「超时黑名单」；
2. 下一轮 build_agent_graph 加载工具时过滤掉黑名单工具（不再注入 system prompt）；
3. 工具结果返回给模型时给出「已超时、已卸载、可换其他工具」的引导。

状态为进程内内存（与压缩熔断 _compact_failures 同风格），
重启/换会话即恢复，不需要持久化。
"""

import logging
import threading
from time import time

logger = logging.getLogger(__name__)

# session_id -> {tool_id: 最近超时时间戳}
_tool_timeouts: dict[str, dict[str, float]] = {}
_lock = threading.Lock()

# 超时工具在卸载后保留在内存中的时长（秒）：期间不再加载；超过后允许重新尝试
_TIMEOUT_TTL = 300  # 5 分钟


def record_tool_timeout(session_id: str, tool_id: str) -> None:
    """记录一次工具调用超时。"""
    if not session_id:
        return
    with _lock:
        _tool_timeouts.setdefault(session_id, {})[tool_id] = time()
    logger.warning("会话 %s 工具 %s 调用超时，已记录（下一轮从可用工具卸载）", session_id, tool_id)


def timed_out_tools(session_id: str) -> set[str]:
    """返回该会话当前处于超时卸载期的工具 id 集合（含过期清理）。"""
    if not session_id:
        return set()
    with _lock:
        bucket = _tool_timeouts.get(session_id, {})
        now = time()
        expired = [tid for tid, ts in bucket.items() if now - ts > _TIMEOUT_TTL]
        for tid in expired:
            del bucket[tid]
        if not bucket:
            _tool_timeouts.pop(session_id, None)
        return set(bucket.keys())


def reset_session_timeouts(session_id: str) -> None:
    """清空某会话的超时记录（新建会话/清空对话时调用）。"""
    if not session_id:
        return
    with _lock:
        _tool_timeouts.pop(session_id, None)


def clear_all_timeouts() -> None:
    """清空全部超时记录（测试用）。"""
    with _lock:
        _tool_timeouts.clear()
