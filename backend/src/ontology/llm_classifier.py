"""轻量级 LLM 查询分类器。

作为规则分类器的增强/替代方案：当配置开启时，使用一次轻量 LLM 调用判断
simple / medium / complex，并尝试识别应使用的业务本体流程 IRI。

任何失败（模型未配置、调用异常、解析失败、置信度低）都会自动降级到规则分类器。
"""

import json
import logging
import re
from typing import Optional, Tuple

from langchain_core.messages import HumanMessage, SystemMessage
from langchain_openai import ChatOpenAI
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.config import settings
from src.db.models import AvailableModel
from src.models.providers import build_chat_model
from src.models.router import ModelRouter
from src.ontology.classifier import QueryClass, classify_query as rule_classify_query, resolve_ontology_process
from src.ontology.retry import run_with_retry

logger = logging.getLogger(__name__)

_SYSTEM_PROMPT = """你是 SoLa 智能文档助手的查询路由分类器。请将用户输入严格分类为以下三类之一：

- simple: 问候、闲聊、纯常识问题，不需要调用任何工具或读取文档。
- medium: 通过调用单个工具即可完成的任务，例如：解析文档、OCR、提取字段、总结、搜索、代码生成。
- complex: 多步骤、强业务规则场景，例如：合同审查、采购审查、风险评估、合规检查、招投标审核，需要按照预定义流程逐步执行。

请严格按以下 JSON 格式输出，不要包含额外说明：
{
  "query_class": "simple|medium|complex",
  "process_iri": "可选，complex 且对应预定义流程时填写",
  "reason": "简短分类理由",
  "confidence": 0.0
}

可选的预定义业务本体流程 IRI（仅当 complex 且明确匹配时填写 process_iri）：
- 合同审查：http://sola.local/ontology/contract-review#ContractReviewFlow
- 采购审查：http://sola.local/ontology/procurement-review#ProcurementReviewFlow
- 文档批量处理（解压压缩包/批量解析/批量提取/文件分拣整理）：http://sola.local/ontology/doc-pipeline#DocPipelineFlow

没有明确匹配流程时，process_iri 必须为空字符串。confidence 为 0~1 的浮点数。"""


def _extract_json(text: str) -> dict:
    """从模型输出中提取 JSON 对象，兼容 markdown 代码块。"""
    text = text.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text)
    try:
        return json.loads(text)
    except Exception:
        match = re.search(r"\{.*\}", text, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(0))
            except Exception:
                pass
    return {}


async def _resolve_classifier_model(
    db: AsyncSession,
    model: Optional[ChatOpenAI] = None,
) -> Optional[ChatOpenAI]:
    """解析分类器要使用的模型，优先级：传入 model > classification 路由 > chat 路由 > 首个可用模型。"""
    if model is not None:
        return model

    router = ModelRouter(db)
    task_type = settings.llm_classifier_task_type or "classification"

    # 1. 尝试专用分类任务路由
    try:
        return await router.get_chat_model(task_type, streaming=False)
    except Exception:
        logger.debug(f"任务类型 '{task_type}' 未配置，尝试 'chat' 路由")

    # 2. 尝试通用 chat 路由
    try:
        return await router.get_chat_model("chat", streaming=False)
    except Exception:
        logger.debug("'chat' 路由未配置，尝试首个可用模型")

    # 3. 兜底：首个 active 模型
    try:
        result = await db.execute(
            select(AvailableModel).where(AvailableModel.is_active == True).order_by(AvailableModel.created_at)
        )
        first = result.scalars().first()
        if first:
            from src.auth.api_key_encryption import is_encrypted, decrypt_api_key
            api_key = first.api_key or ""
            if is_encrypted(api_key):
                api_key = decrypt_api_key(api_key)
            return build_chat_model(
                model_name=first.name,
                base_url=first.base_url,
                api_key=api_key,
                temperature=0.0,
                streaming=False,
                max_tokens=settings.llm_classifier_max_tokens,
                extra_headers=first.extra_headers,  # 透传自定义请求头（内网网关认证）
            )
    except Exception as e:
        logger.warning(f"获取首个可用模型失败: {e}")

    return None


async def classify_with_llm(
    query: str,
    db: AsyncSession,
    model: Optional[ChatOpenAI] = None,
) -> Tuple[QueryClass, Optional[str]]:
    """使用 LLM 对查询进行分类。

    返回 (query_class, process_iri)。当 LLM 不可用时自动降级到规则分类器。
    """
    # 未开启或空查询直接走规则
    if not settings.llm_classifier_enabled:
        return rule_classify_query(query), resolve_ontology_process(query)
    if not query or not query.strip():
        return QueryClass.SIMPLE, None

    # 规则简单模式优先：避免对明显问候/常识也调用 LLM（省钱+低延迟）
    rule_class = rule_classify_query(query)
    if rule_class == QueryClass.SIMPLE:
        return QueryClass.SIMPLE, None

    model = await _resolve_classifier_model(db, model)
    if model is None:
        logger.warning("LLM 分类器未找到可用模型，降级到规则分类")
        return rule_classify_query(query), resolve_ontology_process(query)

    messages = [
        SystemMessage(content=_SYSTEM_PROMPT),
        HumanMessage(content=query.strip()),
    ]

    try:
        response = await run_with_retry(
            model.ainvoke,
            messages,
            max_attempts=2,
            delay=0.2,
            backoff=1.0,
            exceptions=(Exception,),
        )
        content = response.content if hasattr(response, "content") else str(response)
        parsed = _extract_json(content)
    except Exception as e:
        logger.warning(f"LLM 分类器调用失败，降级到规则分类: {e}")
        return rule_classify_query(query), resolve_ontology_process(query)

    confidence = float(parsed.get("confidence", 1.0))
    threshold = settings.llm_classifier_threshold
    if confidence < threshold:
        logger.info(f"LLM 分类置信度 {confidence} 低于阈值 {threshold}，降级到规则分类")
        return rule_classify_query(query), resolve_ontology_process(query)

    qc_str = str(parsed.get("query_class", "")).lower()
    if qc_str == "simple":
        return QueryClass.SIMPLE, None
    if qc_str == "complex":
        process_iri = parsed.get("process_iri") or resolve_ontology_process(query)
        return QueryClass.COMPLEX, process_iri
    # medium 或无法识别
    return QueryClass.MEDIUM, None
