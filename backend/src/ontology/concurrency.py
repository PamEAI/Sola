"""本体模块并发控制工具。

提供按会话、按本体的细粒度锁，以及线程池执行辅助，避免：
- 同一会话被并发恢复/执行
- 同一本体文件被并发修改
- Owlready2 等同步操作阻塞事件循环
"""

import asyncio
from typing import Any, Callable, Coroutine, Optional, TypeVar

T = TypeVar("T")

# 按 session_id 维护 FSM 执行锁
_fsm_session_locks: dict[str, asyncio.Lock] = {}

# 按 ontology_id 维护写锁
_ontology_write_locks: dict[str, asyncio.Lock] = {}

# 本体加载全局信号量，限制同时加载的本体数量
_ontology_load_semaphore: Optional[asyncio.Semaphore] = None
_DEFAULT_MAX_LOADS = 5


def get_load_semaphore(max_concurrent: int = _DEFAULT_MAX_LOADS) -> asyncio.Semaphore:
    """获取本体加载全局信号量。"""
    global _ontology_load_semaphore
    if _ontology_load_semaphore is None:
        _ontology_load_semaphore = asyncio.Semaphore(max_concurrent)
    return _ontology_load_semaphore


def get_session_lock(session_id: str) -> asyncio.Lock:
    """获取指定 FSM 会话的排他锁。"""
    if session_id not in _fsm_session_locks:
        _fsm_session_locks[session_id] = asyncio.Lock()
    return _fsm_session_locks[session_id]


def get_ontology_lock(ontology_id: str) -> asyncio.Lock:
    """获取指定本体的写锁，防止并发修改文件。"""
    if ontology_id not in _ontology_write_locks:
        _ontology_write_locks[ontology_id] = asyncio.Lock()
    return _ontology_write_locks[ontology_id]


async def run_in_thread(
    func: Callable[..., T],
    *args: Any,
    **kwargs: Any,
) -> T:
    """在线程池中运行同步函数，避免阻塞事件循环。"""
    if kwargs:
        return await asyncio.to_thread(lambda: func(*args, **kwargs))
    return await asyncio.to_thread(func, *args)


async def load_ontology_with_semaphore(
    load_func: Callable[..., Coroutine[Any, Any, T]],
    *args: Any,
    **kwargs: Any,
) -> T:
    """在全局信号量限制下执行本体加载。"""
    sem = get_load_semaphore()
    async with sem:
        return await load_func(*args, **kwargs)


def reset_locks_for_test() -> None:
    """测试用：清空所有已创建的锁。"""
    _fsm_session_locks.clear()
    _ontology_write_locks.clear()
