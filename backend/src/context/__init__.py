"""上下文管理模块（三阶段：分级落盘 → 自动压缩 → 预算预警）。

见 docs/上下文管理改造方案.md。
"""

from src.context.tokens import (
    estimate_messages_tokens,
    estimate_text_tokens,
    get_auto_compact_threshold,
    get_context_window,
    get_effective_window,
    calculate_warning_state,
)
from src.context.large_result import (
    maybe_externalize_result,
    cleanup_expired_context_files,
)
from src.context.compactor import (
    auto_compact_messages,
    should_auto_compact,
    generate_compact_summary,
    format_compact_summary,
    build_compressed_messages,
    record_compact_failure,
    record_compact_success,
    auto_compact_blocked,
)

__all__ = [
    "estimate_messages_tokens",
    "estimate_text_tokens",
    "get_auto_compact_threshold",
    "get_context_window",
    "get_effective_window",
    "calculate_warning_state",
    "maybe_externalize_result",
    "cleanup_expired_context_files",
    "auto_compact_messages",
    "should_auto_compact",
    "generate_compact_summary",
    "format_compact_summary",
    "build_compressed_messages",
    "record_compact_failure",
    "record_compact_success",
    "auto_compact_blocked",
]
