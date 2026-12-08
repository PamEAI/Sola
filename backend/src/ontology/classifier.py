"""查询复杂度分类器。

PoC 阶段采用规则 + 关键词的方式，将查询分为三类：
- simple: 闲聊/常识/问候，直接 LLM 回答
- medium: 单工具可解，走现有 ReAct
- complex: 多步骤/强业务规则，走本体驱动路径

后续可扩展为轻量级 LLM 分类器。
"""

import re
from enum import Enum
from typing import Optional


class QueryClass(str, Enum):
    SIMPLE = "simple"
    MEDIUM = "medium"
    COMPLEX = "complex"


# 简单查询模式：问候、闲聊、纯常识
_SIMPLE_PATTERNS = [
    r"^(你好|您好|哈喽|hi|hello|hey|在吗|在么)",
    r"^(谢谢|再见|拜拜|bye)",
    r"^(今天天气|现在几点|你是谁|你能做什么)",
]

# 复杂查询触发词：多步骤业务场景
_COMPLEX_KEYWORDS = [
    "审查",
    "审核",
    "风险评估",
    "合规检查",
    "流程",
    "采购合同",
    "服务合同",
    "合同审查",
    "演示文稿",
    "幻灯片",
    # 文档批量处理（2026-08-09，doc-pipeline 剧本）
    "解包",
    "解压",
    "压缩包",
    "批量解析",
    "批量提取",
    "批量处理",
    "文件分拣",
    "整理文件",
    "批量重命名",
]

# 采购业务关键词
_PROCUREMENT_KEYWORDS = [
    "采购",
    "采购订单",
    "供应商",
    "报价",
    "招投标",
    "采购审查",
]


def classify_query(query: str) -> QueryClass:
    """对查询进行复杂度分类。"""
    if not query:
        return QueryClass.SIMPLE

    text = query.strip()

    # 1. 简单模式优先
    for pattern in _SIMPLE_PATTERNS:
        if re.search(pattern, text, re.IGNORECASE):
            return QueryClass.SIMPLE

    # 2. 复杂业务关键词
    lower = text.lower()
    for kw in _COMPLEX_KEYWORDS:
        if kw in lower:
            return QueryClass.COMPLEX

    # 3. 默认中等：单工具可能可解
    return QueryClass.MEDIUM


def resolve_ontology_process(query: str) -> Optional[str]:
    """根据查询关键词解析应使用的本体流程 IRI（PoC 硬编码映射）。"""
    lower = query.lower()

    # 压缩包处理名词 + 动词组合（避免“这个包是什么”类查询误入）
    _ARCHIVE_NOUNS = ["压缩包", "zip", "rar", "7z", "tar"]
    _ARCHIVE_VERBS = ["解开", "解压", "解包", "处理", "解析", "提取", "整理", "批量"]
    if any(n in lower for n in _ARCHIVE_NOUNS) and any(v in lower for v in _ARCHIVE_VERBS):
        return "http://sola.local/ontology/doc-pipeline#DocPipelineFlow"

    # 批量处理关键词直接映射
    for kw in ["批量解析", "批量提取", "批量处理", "文件分拣", "整理文件", "批量重命名", "解压后解析", "解包后解析"]:
        if kw in lower:
            return "http://sola.local/ontology/doc-pipeline#DocPipelineFlow"

    # 采购业务优先映射到采购审查流程
    for kw in _PROCUREMENT_KEYWORDS:
        if kw in lower:
            return "http://sola.local/ontology/procurement-review#ProcurementReviewFlow"

    # 合同类业务映射到合同审查流程
    if "合同" in lower or "审查" in lower or "审核" in lower:
        return "http://sola.local/ontology/contract-review#ContractReviewFlow"
    return None


async def classify_query_async(
    query: str,
    db,
    model=None,
) -> tuple[QueryClass, Optional[str]]:
    """异步分类入口：优先使用 LLM 分类器（如开启），否则回退到规则分类器。

    返回 (query_class, process_iri)。
    """
    from src.ontology.llm_classifier import classify_with_llm

    return await classify_with_llm(query, db, model=model)
