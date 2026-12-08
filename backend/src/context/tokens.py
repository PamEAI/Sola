"""上下文 token 估算与窗口/阈值计算。

借鉴 Claude Code（update/claude-code-source/src/services/compact/autoCompact.ts、
microCompact.ts）的预算管理思想：

- effectiveWindow = 模型窗口 - 摘要输出预留（给压缩动作本身留座）
- 自动压缩阈值 = effectiveWindow - buffer（提前触发，避免满仓才压缩）
- 估算采用保守 padding（×4/3），近似场景宁可多算不可少算
"""

from typing import Optional

from src.config import settings

# 常见模型上下文窗口映射（token）；未知模型回退 context_window_default
# 增量模型名匹配规则：包含即命中（大小写不敏感），列表在前者优先。
MODEL_CONTEXT_WINDOWS: list[tuple[str, int]] = [
    ("deepseek-v4", 128_000),
    ("deepseek-v3", 128_000),
    ("deepseek-r1", 128_000),
    ("qwen3.6-35b-a3b", 131_072),
    ("qwen3", 131_072),
    ("qwen2.5", 131_072),
    ("kimi-k2.6", 128_000),
    ("moonshot", 128_000),
    ("glm", 128_000),
    ("gpt-4", 128_000),
    ("gpt-4o", 128_000),
    ("gpt-4.1", 1_000_000),
    ("claude", 200_000),
    ("llama-3", 131_072),
    ("llama3", 131_072),
]


def get_context_window(model_name: Optional[str]) -> int:
    """返回指定模型（或默认）的上下文窗口大小（token）。"""
    if model_name:
        name = model_name.lower()
        for key, window in MODEL_CONTEXT_WINDOWS:
            if key in name:
                return window
    return settings.context_window_default


def get_effective_window(model_name: Optional[str]) -> int:
    """effectiveWindow = 窗口 - 摘要输出预留（给压缩动作本身留座）。"""
    return max(
        4_000,
        get_context_window(model_name) - settings.context_compact_output_reserve,
    )


def get_auto_compact_threshold(model_name: Optional[str]) -> int:
    """自动压缩触发阈值。

    默认（Claude Code 同源）：effectiveWindow - buffer，提前于窗口耗尽。
    可配置 context_compact_percent 按 effectiveWindow 百分比覆盖
    （如 80 = effective×80%），且 clamp 不超过默认绝对值阈值——
    防止设得过高时触发比默认还晚（Claude Code CLAUDE_AUTOCOMPACT_PCT_OVERRIDE 语义）。
    """
    effective = get_effective_window(model_name)
    default_threshold = max(2_000, effective - settings.context_compact_buffer)
    percent = settings.context_compact_percent
    if percent and 0 < percent <= 100:
        pct_threshold = int(effective * percent / 100)
        return min(max(2_000, pct_threshold), default_threshold)
    return default_threshold


def get_blocking_limit(model_name: Optional[str]) -> int:
    """阻塞硬停阈值：effectiveWindow - blocking_buffer（Claude Code
    MANUAL_COMPACT_BUFFER_TOKENS 语义）。超过该值且压缩失败时阻止干活
    （防 prompt_too_long），压缩成功则以压缩后消息继续。
    """
    return max(
        2_000,
        get_effective_window(model_name) - settings.context_blocking_buffer,
    )


def estimate_text_tokens(text: str) -> int:
    """粗略 token 估算：中文/全角字符按 ~1 token/字，ASCII 按 ~chars/4。

    Claude Code 用 roughTokenCountEstimation（~chars/4）后统一 ×4/3 padding；
    中文场景 1 字≈1 token 更贴近实际，ASCII 仍按 chars/4。
    """
    if not text:
        return 0
    ascii_count = 0
    cjk_count = 0
    for ch in text:
        o = ord(ch)
        if o < 128:
            ascii_count += 1
        else:
            cjk_count += 1
    # 中文按 1 token/字（保守），ASCII 按 chars/4；整体再 padding 4/3
    return max(1, int((cjk_count + ascii_count / 4) * 4 / 3))


def estimate_messages_tokens(messages: list[dict]) -> int:
    """估算 LangChain 风格消息列表（{role, content} 或 LangChain BaseMessage）的 token 数。

    兼容两种输入：
    - dict：取 ``content`` 字段
    - 带 ``type``/``content`` 属性的对象（LangChain 消息，如 HumanMessage）
    """
    total = 0
    for m in messages or []:
        if isinstance(m, dict):
            content = m.get("content", "")
            # tool 消息的结构化 data 也计入（保守）
            if isinstance(content, str):
                total += estimate_text_tokens(content)
            elif isinstance(content, list):
                for block in content:
                    if isinstance(block, dict):
                        text = block.get("text") or block.get("content")
                        if isinstance(text, str):
                            total += estimate_text_tokens(text)
                        elif isinstance(text, list):
                            for sub in text:
                                if isinstance(sub, dict):
                                    total += estimate_text_tokens(
                                        str(sub.get("text") or sub.get("content") or "")
                                    )
        else:
            # LangChain BaseMessage
            content = getattr(m, "content", "")
            if isinstance(content, str):
                total += estimate_text_tokens(content)
            elif isinstance(content, list):
                for block in content:
                    if isinstance(block, dict):
                        text = block.get("text") or block.get("content")
                        if isinstance(text, str):
                            total += estimate_text_tokens(text)
    # JSON 包装开销：每条消息约 20 token
    total += 20 * len(messages or [])
    return total


def calculate_warning_state(
    token_estimate: int, model_name: Optional[str] = None
) -> dict:
    """预算预警状态分档（借鉴 Claude Code calculateTokenWarningState）。

    Returns:
        {percent_left, level, tokens, threshold} —
        level ∈ {"ok", "warning", "critical"}
    """
    threshold = get_auto_compact_threshold(model_name)
    percent_left = max(
        0, round(((threshold - token_estimate) / threshold) * 100)
    )
    if token_estimate <= 0:
        return {
            "percent_left": 100,
            "level": "ok",
            "tokens": 0,
            "threshold": threshold,
        }
    warning_tokens = threshold - settings.context_warning_buffer
    if token_estimate >= warning_tokens and percent_left <= 10:
        level = "critical"
    elif token_estimate >= warning_tokens and percent_left <= 25:
        level = "warning"
    else:
        level = "ok"
    return {
        "percent_left": percent_left,
        "level": level,
        "tokens": token_estimate,
        "threshold": threshold,
    }
