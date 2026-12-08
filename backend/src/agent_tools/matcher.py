"""Agent 工具匹配器：根据用户输入匹配最合适的工具。"""

import re
from typing import List, Optional
from sqlalchemy.ext.asyncio import AsyncSession

from src.agent_tools.registry import list_active_tools
from src.db.models import AgentTool

DEFAULT_TOP_K = 5


async def match_tools(
    db: AsyncSession,
    query: str,
    domain_hint: Optional[str] = None,
    file_types: Optional[List[str]] = None,
    top_k: int = DEFAULT_TOP_K,
) -> List[AgentTool]:
    """根据用户查询匹配 Top-K 工具候选。

    匹配逻辑：
    1. 获取所有 active 工具（可按照 domain_hint 过滤）；
    2. 对 query 与每个工具的 trigger_keywords 做关键词命中统计；
    3. 支持 trigger_patterns 正则加分；
    4. 根据文件类型做辅助加权；
    5. 按命中数降序、priority 升序返回前 top_k 个。
    """
    query_lower = query.lower()
    tools = await list_active_tools(db, domain=domain_hint)

    candidates = []
    for tool in tools:
        # 本体专属工具不参与自由对话匹配，仅由本体 FSM 按 tool_id 调用
        if getattr(tool, "scope", None) == "ontology":
            continue
        score = _keyword_score(query_lower, tool.trigger_keywords or "")
        score += _pattern_score(query_lower, tool.trigger_patterns or [])
        score += _file_type_score(file_types or [], tool.runtime_config or {})

        if score > 0:
            candidates.append((score, tool.priority, tool))

    # 排序：命中分数降序，priority 升序
    candidates.sort(key=lambda x: (-x[0], x[1]))
    return [tool for _, _, tool in candidates[:top_k]]


def _keyword_score(query: str, keywords: str) -> int:
    """统计关键词命中次数。

    支持完整命中和子串互助：当关键词未完整出现在 query 中时，
    尝试匹配 keyword 中长度 >=2 的子串，命中即按子串长度加分。
    这样中文关键词如 "文档解析" 也能在 "帮我解析 PDF" 中通过 "解析" 获得命中。
    """
    if not keywords:
        return 0
    score = 0
    for kw in keywords.split(","):
        kw = kw.strip().lower()
        if not kw:
            continue
        if kw in query:
            score += len(kw)
            continue
        # 子串互助：从较长子串开始匹配，最多取前 4 个字符长度
        max_len = min(len(kw), 4)
        for length in range(max_len, 1, -1):
            matched = False
            for i in range(len(kw) - length + 1):
                sub = kw[i:i + length]
                if sub in query:
                    score += length
                    matched = True
                    break
            if matched:
                break
    return score


def _pattern_score(query: str, patterns: List[str]) -> int:
    """正则匹配加分，命中一次加 2 分。"""
    if not patterns:
        return 0
    score = 0
    for pattern in patterns:
        try:
            if re.search(pattern, query, re.IGNORECASE):
                score += 2
        except re.error:
            continue
    return score


def _file_type_score(file_types: List[str], runtime_config: dict) -> int:
    """根据上传文件类型与工具支持类型做辅助加权。"""
    if not file_types:
        return 0
    supported = runtime_config.get("supported_file_types", [])
    if not supported:
        return 0
    # 只要有一种上传文件类型被工具支持，加 1 分
    for ft in file_types:
        if ft.lower() in [s.lower() for s in supported]:
            return 1
    return 0
