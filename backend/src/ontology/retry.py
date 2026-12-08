"""通用异步重试工具。

用于包装本体加载、LLM 调用、工具执行等可能因瞬时网络/IO 失败的操作。
"""

import asyncio
import functools
import logging
import random
from typing import Any, Callable, Iterable, Optional, TypeVar

logger = logging.getLogger(__name__)

T = TypeVar("T")

_RETRY_KWARGS = {
    "max_attempts",
    "delay",
    "backoff",
    "jitter",
    "exceptions",
    "on_retry",
    "predicate",
}


class RetryExhaustedError(Exception):
    """所有重试尝试均失败时抛出。"""

    def __init__(self, message: str, attempts: int, last_error: Optional[Exception] = None):
        super().__init__(message)
        self.attempts = attempts
        self.last_error = last_error


def async_retry(
    max_attempts: int = 3,
    delay: float = 0.5,
    backoff: float = 2.0,
    jitter: bool = True,
    exceptions: Iterable[type[Exception]] = (Exception,),
    on_retry: Optional[Callable[[Exception, int], Any]] = None,
    predicate: Optional[Callable[[Exception], bool]] = None,
) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """异步函数重试装饰器。

    Args:
        max_attempts: 最大尝试次数（含首次）。
        delay: 首次失败后等待秒数。
        backoff: 退避乘数。
        jitter: 是否加入随机抖动，避免惊群。
        exceptions: 需要捕获并触发重试的异常类型。
        on_retry: 每次重试前的回调，参数为 (exception, attempt)。
        predicate: 额外判断函数，返回 False 时不再重试。
    """

    def decorator(func: Callable[..., Any]) -> Callable[..., Any]:
        @functools.wraps(func)
        async def wrapper(*args: Any, **kwargs: Any) -> Any:
            runtime_kwargs = {k: kwargs.pop(k) for k in list(kwargs) if k in _RETRY_KWARGS}
            _max_attempts = runtime_kwargs.get("max_attempts", max_attempts)
            _delay = runtime_kwargs.get("delay", delay)
            _backoff = runtime_kwargs.get("backoff", backoff)
            _jitter = runtime_kwargs.get("jitter", jitter)
            _exceptions = runtime_kwargs.get("exceptions", exceptions)
            _on_retry = runtime_kwargs.get("on_retry", on_retry)
            _predicate = runtime_kwargs.get("predicate", predicate)

            current_delay = _delay
            last_error: Optional[Exception] = None
            exception_types = tuple(_exceptions)

            for attempt in range(1, _max_attempts + 1):
                try:
                    return await func(*args, **kwargs)
                except exception_types as e:
                    last_error = e
                    if attempt == _max_attempts:
                        break
                    if _predicate and not _predicate(e):
                        logger.warning(f"{func.__name__} 异常不满足重试条件，直接抛出: {e}")
                        raise
                    logger.warning(f"{func.__name__} 第 {attempt} 次失败: {e}，{current_delay:.2f}s 后重试")
                    if _on_retry:
                        try:
                            _on_retry(e, attempt)
                        except Exception:
                            pass
                    await asyncio.sleep(
                        current_delay * (1 + random.random() * 0.3) if _jitter else current_delay
                    )
                    current_delay *= _backoff

            raise RetryExhaustedError(
                f"{func.__name__} 在 {_max_attempts} 次尝试后仍失败",
                attempts=_max_attempts,
                last_error=last_error,
            ) from last_error

        return wrapper

    return decorator


async def run_with_retry(
    coro: Callable[..., Any],
    *args: Any,
    max_attempts: int = 3,
    delay: float = 0.5,
    backoff: float = 2.0,
    jitter: bool = True,
    exceptions: Iterable[type[Exception]] = (Exception,),
    on_retry: Optional[Callable[[Exception, int], Any]] = None,
    predicate: Optional[Callable[[Exception], bool]] = None,
    **kwargs: Any,
) -> Any:
    """对单个协程/可调用对象执行重试，keyword 参数会透传给目标协程。"""
    current_delay = delay
    last_error: Optional[Exception] = None
    exception_types = tuple(exceptions)

    for attempt in range(1, max_attempts + 1):
        try:
            return await coro(*args, **kwargs)
        except exception_types as e:
            last_error = e
            if attempt == max_attempts:
                break
            if predicate and not predicate(e):
                logger.warning(f"{coro.__name__} 异常不满足重试条件，直接抛出: {e}")
                raise
            logger.warning(f"{coro.__name__} 第 {attempt} 次失败: {e}，{current_delay:.2f}s 后重试")
            if on_retry:
                try:
                    on_retry(e, attempt)
                except Exception:
                    pass
            await asyncio.sleep(
                current_delay * (1 + random.random() * 0.3) if jitter else current_delay
            )
            current_delay *= backoff

    raise RetryExhaustedError(
        f"{coro.__name__} 在 {max_attempts} 次尝试后仍失败",
        attempts=max_attempts,
        last_error=last_error,
    ) from last_error
