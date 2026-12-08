"""会话摘要压缩（上下文管理第二阶段 Auto Compact）。

借鉴 Claude Code：
- 摘要提示词采用 9 章节结构化模板（``BASE_COMPACT_PROMPT``），思考过程放
  ``<analysis>``、最终摘要放 ``<summary>``，注入前剥离 analysis；
- 压缩 ≠ 摘要：压缩后保留最近 N 轮原文（``context_keep_recent_rounds``），
  并输出「压缩边界」信息供前端重建现场；
- 熔断：连续失败 ``context_compact_max_failures`` 次后本会话暂停自动压缩，
  防止「上下文已不可恢复超限」时每轮空耗 API（Claude Code MAX_CONSECUTIVE_AUTOCOMPACT_FAILURES）。
"""

import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from langchain_core.messages import SystemMessage, HumanMessage

from src.config import settings
from src.models.router import ModelRouter
from src.context.tokens import (
    estimate_messages_tokens,
    get_auto_compact_threshold,
)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# 压缩前原始消息归档（方案 B：折叠展示 + 后台可回看）
# 落盘 {exports}/_context/{session_id}/pre_compact_messages.json，
# 复用大工具结果落盘目录（_context 在 exports 白名单内、按保留天数清理）。
# ---------------------------------------------------------------------------

_ARCHIVE_FILENAME = "pre_compact_messages.json"


def _archive_path(session_id: str) -> Path:
    return Path(settings.context_dir) / (session_id or "default") / _ARCHIVE_FILENAME


def archive_pre_compact_messages(
    session_id: str,
    messages: list[dict],
    compacted_count: int = 0,
) -> Optional[str]:
    """把压缩前的原始消息落盘归档（每次压缩覆盖写，保留最近一次压缩前的完整历史）。

    消息格式沿用前端 conversation 口径（{role, content}，已排除 tool 消息）。
    返回相对路径（_context/{session_id}/pre_compact_messages.json）供下载；
    IO 失败静默返回 None（不中断压缩主流程）。
    """
    try:
        path = _archive_path(session_id)
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "session_id": session_id,
            "archived_at": datetime.now(timezone.utc).isoformat(),
            "compacted_count": compacted_count,
            "messages": messages,
        }
        path.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8"
        )
        rel = Path("_context") / (session_id or "default") / _ARCHIVE_FILENAME
        logger.info(
            "会话 %s 压缩前消息已归档（%d 条）→ %s",
            session_id,
            len(messages),
            rel.as_posix(),
        )
        return rel.as_posix()
    except OSError as e:
        logger.warning(f"压缩前消息归档失败（忽略，不影响压缩）: {e}")
        return None


def load_archived_messages(session_id: str) -> Optional[dict]:
    """读取该会话压缩前归档的原始消息；无归档返回 None。"""
    path = _archive_path(session_id)
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        logger.warning(f"读取压缩前归档失败: {e}")
        return None


# ---------------------------------------------------------------------------
# 熔断状态（进程内，按 session_id）
# ---------------------------------------------------------------------------

_compact_failures: dict[str, int] = {}


def record_compact_failure(session_id: str) -> int:
    """记录一次自动压缩失败，返回累计失败次数。"""
    count = _compact_failures.get(session_id, 0) + 1
    _compact_failures[session_id] = count
    if count >= settings.context_compact_max_failures:
        logger.warning(
            "会话 %s 自动压缩连续失败 %d 次，本次会话暂停自动压缩（熔断）",
            session_id,
            count,
        )
    return count


def record_compact_success(session_id: str) -> None:
    """自动压缩成功后清零失败计数。"""
    _compact_failures.pop(session_id, None)


def auto_compact_blocked(session_id: str) -> bool:
    """是否已触发熔断（连续失败达上限）。"""
    return _compact_failures.get(session_id, 0) >= settings.context_compact_max_failures


def reset_compact_failures(session_id: Optional[str] = None) -> None:
    """重置熔断计数（测试/手动压缩后可用）。"""
    if session_id is None:
        _compact_failures.clear()
    else:
        _compact_failures.pop(session_id, None)


# ---------------------------------------------------------------------------
# 摘要提示词（借鉴 Claude Code BASE_COMPACT_PROMPT，中文化）
# ---------------------------------------------------------------------------

COMPACT_PROMPT = """你的任务是为以下对话生成一份详细的结构化摘要，重点是用户的明确请求与你的工作过程。
这份摘要将用于在上下文耗尽后继续同一会话，必须足够详细，足以在没有原始对话的情况下继续工作。

请按以下章节组织摘要：

1. 主要请求与意图：详细记录用户的所有明确请求与意图
2. 关键技术概念：列出讨论中涉及的重要技术概念、主题、术语
3. 涉及的文件与关键内容：列举查看、修改或生成的文件（含文件路径），
   注明这些文件为何重要，附上关键的数据片段、表格、条款或代码
4. 错误与修复：列出遇到的错误及修复方式；特别注意用户的反馈，
   尤其是用户要求你改变做法的地方
5. 问题解决：记录已解决的问题与仍在进行中的排查
6. 全部用户消息：逐条列出所有非工具结果的用户消息（对理解用户反馈与意图变化至关重要）
7. 待办任务：列出用户明确要求但尚未完成的任务
8. 当前工作：精确描述压缩请求前正在做的事，重点是最新的用户与助手消息，
   附上文件名与关键片段
9. 可选的下一步：列出与最近工作直接相关的下一步动作；必须与用户最近的明确请求一致，
   不得开始无关的新任务；如有必要引用最近对话原文防止理解漂移

要求：
- 将你的思考组织过程放在 <analysis> 标签内（不会被展示）
- 将最终摘要放在 <summary> 标签内
- 不要调用任何工具，只输出文本
"""


def build_transcript(messages: list[dict]) -> str:
    """把消息列表转成「role: content」文本，供摘要模型阅读。"""
    lines = []
    for m in messages or []:
        if isinstance(m, dict):
            role = m.get("role", "user")
            content = m.get("content", "")
            if isinstance(content, str) and content:
                lines.append(f"[{role}] {content}")
    return "\n\n".join(lines) if lines else "（对话为空）"


def format_compact_summary(raw: str) -> str:
    """剥离 <analysis> 草稿区，替换 <summary> 标签为可读章节头。"""
    text = raw or ""
    import re

    # 剥离 analysis 草稿区
    text = re.sub(r"<analysis>[\s\S]*?</analysis>", "", text)
    # 提取 <summary> 内容
    match = re.search(r"<summary>([\s\S]*?)</summary>", text)
    if match:
        text = f"会话摘要：\n{match.group(1).strip()}"
    else:
        text = re.sub(r"</?summary>", "", text)
    # 压缩多余空行
    text = re.sub(r"\n{3,}", "\n\n", text).strip()
    return text


def make_summary_message(summary: str, kept_rounds: int) -> dict:
    """构造压缩摘要 user 消息（is_compact_summary 标记供前端特殊渲染）。"""
    return {
        "role": "user",
        "content": (
            f"以下是此前对话的压缩摘要（较早的历史已压缩，最近 {kept_rounds} 轮保留原文）。"
            "请基于摘要与保留的最近消息继续回答，不要复述摘要内容。\n\n"
            f"{summary}"
        ),
        "is_compact_summary": True,
    }


def build_compressed_messages(
    messages: list[dict],
    summary: str,
    keep_rounds: Optional[int] = None,
) -> list[dict]:
    """构造压缩后消息列表：摘要消息 + 保留最近 keep_rounds 轮原文。

    keep_rounds 按「user 消息出现次数」计数：从末尾往前保留最后 N 个
    user 消息及其后的所有消息（含当前轮）。system 消息不参与压缩与保留
    （由 build_agent_graph 每次重建）。
    """
    keep_rounds = keep_rounds or settings.context_keep_recent_rounds
    summary_msg = make_summary_message(summary, keep_rounds)

    user_indices = [
        i
        for i, m in enumerate(messages or [])
        if isinstance(m, dict) and m.get("role") == "user"
    ]
    if not user_indices:
        return [summary_msg]

    if len(user_indices) > keep_rounds:
        start = user_indices[-keep_rounds]
    else:
        start = 0
    kept = [m for m in (messages or [])[start:] if isinstance(m, dict) and m.get("role") != "system"]
    return [summary_msg] + kept


async def generate_compact_summary(
    messages: list[dict],
    db,
    instructions: Optional[str] = None,
    model_name: Optional[str] = None,
) -> str:
    """调用 summarize 路由（未配置回退 chat）生成会话摘要。

    Args:
        messages: 待压缩消息（dict 列表，{role, content}）
        db: AsyncSession（模型路由查询）
        instructions: 可选压缩关注点
        model_name: 可选显式模型（与 agent 对话模型一致时优先）

    Raises:
        ValueError: 无可用模型时
    """
    router = ModelRouter(db)
    model = None
    if model_name:
        try:
            model = await router.get_chat_model_by_name(model_name, temperature=0.3, streaming=False)
        except Exception:
            model = None
    if model is None:
        try:
            model = await router.get_chat_model("summarize", streaming=False)
        except Exception:
            model = await router.get_chat_model("chat", streaming=False)
    # 摘要输出上限：覆盖 build_chat_model 默认 4096
    try:
        model.max_tokens = settings.context_summary_max_output_tokens
    except Exception:
        pass

    prompt = COMPACT_PROMPT
    if instructions and instructions.strip():
        prompt += f"\n\n附加要求：\n{instructions}"

    transcript = build_transcript(messages)
    # 防止摘要请求本身超长：截断输入（超过窗口一半的部分丢弃最旧）
    max_input_chars = max(
        4_000,
        int((get_auto_compact_threshold(model_name) * 3) // 2),
    )
    if len(transcript) > max_input_chars:
        logger.info("摘要输入过长（%d 字符），截断至 %d 字符", len(transcript), max_input_chars)
        transcript = transcript[-max_input_chars:]

    resp = await model.ainvoke(
        [
            SystemMessage(content=prompt),
            HumanMessage(content=transcript),
        ]
    )
    raw = resp.content if isinstance(resp.content, str) else str(resp.content)
    return format_compact_summary(raw)


def should_auto_compact(
    messages: list[dict],
    model_name: Optional[str] = None,
    session_id: Optional[str] = None,
) -> bool:
    """是否触发自动压缩：估算 token ≥ 阈值，且开关开、熔断未触发。"""
    if not settings.context_auto_compact_enabled:
        return False
    if session_id and auto_compact_blocked(session_id):
        return False
    tokens = estimate_messages_tokens(messages)
    threshold = get_auto_compact_threshold(model_name)
    if tokens <= 0:
        return False
    return tokens >= threshold


async def auto_compact_messages(
    messages: list[dict],
    db,
    session_id: str,
    model_name: Optional[str] = None,
    instructions: Optional[str] = None,
) -> Optional[dict]:
    """自动压缩入口：估算 → 摘要 → 构造压缩后消息。

    Returns:
        {"summary", "compacted_messages", "compacted_count", "kept_count",
         "token_before", "token_after"} — 成功时；失败/未触发时 None。
        失败时已计入熔断。
    """
    if not should_auto_compact(messages, model_name, session_id):
        return None
    token_before = estimate_messages_tokens(messages)
    try:
        summary = await generate_compact_summary(messages, db, instructions, model_name)
    except Exception as e:
        record_compact_failure(session_id)
        logger.warning("会话 %s 自动压缩摘要生成失败（熔断 %d/%d）: %s",
                       session_id, _compact_failures.get(session_id, 0),
                       settings.context_compact_max_failures, e)
        return None

    compacted = build_compressed_messages(messages, summary)
    record_compact_success(session_id)
    token_after = estimate_messages_tokens(compacted)
    return {
        "summary": summary,
        "compacted_messages": compacted,
        "compacted_count": len(messages) - len(compacted) + 1,  # 摘要消息计入
        "kept_count": len(compacted) - 1,
        "token_before": token_before,
        "token_after": token_after,
    }
