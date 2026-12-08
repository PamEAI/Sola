import logging
from typing import Optional
from langchain_core.messages import SystemMessage
from langgraph.prebuilt import create_react_agent
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.models import AvailableModel
from src.auth.api_key_encryption import is_encrypted, decrypt_api_key
from src.models.router import ModelRouter
from src.models.providers import build_chat_model
from src.tools.document_parse import document_parse
from src.tools.ocr_recognize import ocr_recognize
from src.tools.code_generate import code_generate
from src.tools.image_understand import image_understand
from src.tools.information_extract import information_extract
from src.tools.universal_doc_extract import universal_doc_extract
from src.tools.web_search import web_search
from src.agent_tools import load_matched_tools, match_tools, inject_prompt_instructions
from src.agent_tools.loader import load_tools_by_ids
from src.context.tokens import get_context_window

BASE_SYSTEM_PROMPT = """你是 SoLa 智能文档助手，一个全能的AI助手。你可以调用工具来帮助用户完成任务。

工作规则：
1. 分析用户需求，判断是否需要调用工具
2. 如果需要工具，调用相应工具
3. 如果不需要工具，直接回答用户
4. 每次最多调用一个工具
5. 工具调用后，你会收到执行结果，然后生成最终回复
6. 当系统注入了【动态工具指令】时，请严格遵循该指令执行；不得引用未注入的其他规则
7. 工具执行结果会通过独立卡片展示给用户，因此在最终回复中不要重复复述工具的原始输出内容；只需基于结果进行分析、总结或回答用户问题
8. 输出必须完整：禁止以「// ...」「// 其余代码」「TODO」「此处省略」「为简洁起见」「其余同理」等方式截断或省略内容；用户要求几项交付物就完整交付几项。若接近输出长度上限，在完整段落/函数边界处结束，并以「[PAUSED — 已完成 X/Y，发送"继续"从下一节继续]」收尾；收到"继续"后从中断点精确续写，不重复已输出内容
9. 禁止编造或复述文件路径：工具生成的文件会自动以「生成文件」下载卡片展示给用户，你无需（也无能力）提供下载链接；不要在回复中编造、推测或复述任何文件路径（如 /data/exports/xxx.pdf）；若平台未提供下载卡片，应说明文件不可用或建议重试，绝不自行给出路径让用户去服务器查找
"""


def _build_system_prompt(file_refs: Optional[list[str]] = None) -> str:
    prompt = BASE_SYSTEM_PROMPT
    if file_refs:
        refs_text = "\n".join(file_refs)
        prompt += (
            "\n\n【重要：用户已上传多个文件，你必须执行“重点阅读 → 思考 → 采纳 → 总结输出”的完整流程】\n"
            f"本次对话用户共上传 {len(file_refs)} 个文件。这些文件通常是对问题的补充材料，特别是涉及数据、表格、条款、时间、数字时，你必须在充分阅读、思考并采纳文件内容后再给出总结性回答。\n\n"
            "处理要求：\n"
            "1. 重点阅读：对每个上传文件，必须根据其类型调用合适工具进行完整读取/理解，不能跳过任何一个文件：\n"
            "   - 图片（jpg/png/gif/webp/bmp）：若包含文字、数据、表格，优先使用 ocr_recognize 精确提取文字；若需要理解图像语义，可使用 image_understand\n"
            "   - PDF/Word/Excel/PPT/TXT/Markdown：优先使用 document_parse 提取全文；若用户要求提取特定字段，可使用 information_extract\n"
            "   - 多页扫描件、复杂图文混排或需要跨页汇总：优先使用 universal_doc_extract\n"
            "2. 深入思考：读取每个文件后，分析其与用户问题的关系，判断哪些信息是回答所必需的关键依据，哪些可以忽略。\n"
            "3. 充分采纳：在最终回答中，必须体现你对文件内容的吸收。涉及文件里的数据、结论、数字、术语、时间、人物、机构时，应优先引用原文或工具返回的精确内容，禁止编造。\n"
            "4. 总结输出：只有在完成上述阅读、思考、采纳步骤后，才给出结构化的总结性回答。若用户要求总结、对比、列出要点，请先说明关键依据来源，再给出综合结论。\n"
            "5. 多文件协作：如果用户没有明确要求只分析某个文件，你必须主动、逐一处理所有上传文件，并在回答中分文件或分主题说明各文件的主要贡献。\n"
            "6. 持续调用：你可以多次调用工具（每次一个），直到掌握足够信息后再给出最终答案；不要在没有读取文件时就下结论。\n"
            "7. 错误透明：如果某个文件读取失败或无法识别，请在最终回答中明确说明，不要假装该文件不存在。\n\n"
            "文件列表：\n"
            f"{refs_text}"
        )
    return prompt

TOOLS = [
    document_parse,
    ocr_recognize,
    code_generate,
    image_understand,
    information_extract,
    universal_doc_extract,
    web_search,
]


# Models known to not support tool calling via Ollama/OpenAI compat endpoint.
# These will be transparently swapped to the configured "chat" task model.
_NON_TOOL_MODELS = {"deepseek-r1:14b", "deepseek-r1:32b"}


def _model_supports_tools(model_name: Optional[str]) -> bool:
    if not model_name:
        return False
    name = model_name.lower()
    # deepseek-r1 系列不是工具调用模型，会透明切换到 chat 任务模型。
    return all(bad not in name for bad in ("deepseek-r1",))


# 单次构建中粘性加载的历史工具数量上限，避免长会话工具表无限膨胀
_STICKY_TOOL_LIMIT = 10


async def _collect_history_tool_names(
    checkpointer: Optional[AsyncPostgresSaver],
    thread_id: Optional[str],
) -> list[str]:
    """从 checkpoint 历史消息中收集本会话已调用过的工具名（按出现顺序去重）。

    用于会话粘性加载：本轮 query（如“再改一下”）可能不命中任何工具关键词，
    但模型会按对话上下文再次调用上一轮的动态工具；若工具不在本轮 tools 中，
    LangGraph 会报 "xxx is not a valid tool"。
    """
    if not checkpointer or not thread_id:
        return []
    try:
        checkpoint = await checkpointer.aget({"configurable": {"thread_id": thread_id}})
    except Exception as e:
        logging.debug(f"读取历史 checkpoint 失败（忽略粘性加载）: {e}")
        return []
    channel_values = (checkpoint or {}).get("channel_values") or {}
    messages = channel_values.get("messages") or []
    names: list[str] = []
    seen: set[str] = set()
    for msg in messages:
        for tc in getattr(msg, "tool_calls", None) or []:
            name = tc.get("name") if isinstance(tc, dict) else getattr(tc, "name", None)
            if name and name not in seen:
                seen.add(name)
                names.append(name)
    return names


async def build_agent_graph(
    db: AsyncSession,
    model_name: Optional[str] = None,
    task_type: str = "parse",
    checkpointer: Optional[AsyncPostgresSaver] = None,
    file_refs: Optional[list[str]] = None,
    query: Optional[str] = None,
    session_id: Optional[str] = None,
):
    """构建一个 LangGraph ReAct Agent。

    Args:
        db: 数据库会话
        model_name: 默认对话模型名称（优先使用）
        task_type: 任务类型（当 model_name 为空时，从路由配置解析）
        checkpointer: PostgresSaver 实例（用于持久化对话状态）
        file_refs: 已上传文件引用列表，会加入 system prompt
        query: 用户当前查询文本，用于动态匹配工具
        session_id: 会话 ID（thread_id），用于从历史消息粘性加载已调用过的工具
    """
    router = ModelRouter(db)

    # Validate explicit model; fall back to server defaults if it is unknown/inactive.
    if model_name and not await router.resolve_model(model_name):
        logging.warning(f"Requested model '{model_name}' not found in available models; using server default")
        model_name = None

    async def _fallback_to_first_available():
        result = await db.execute(
            select(AvailableModel).where(AvailableModel.is_active == True).order_by(AvailableModel.created_at)
        )
        model = result.scalars().first()
        if not model:
            raise ValueError("可用模型池中没有任何可用模型，请先配置模型")
        api_key = model.api_key or ""
        if is_encrypted(api_key):
            api_key = decrypt_api_key(api_key)
        return build_chat_model(
            model_name=model.name,
            base_url=model.base_url,
            api_key=api_key,
            temperature=0.7,
            streaming=True,
            extra_headers=model.extra_headers,  # 透传自定义请求头（内网网关认证）
        )

    if model_name and _model_supports_tools(model_name):
        try:
            model = await router.get_chat_model_by_name(model_name)
        except Exception:
            model = await _fallback_to_first_available()
    else:
        # Either no explicit model or the requested model does not support tools.
        # Use the "chat" task route (general对话 model) which should support tools.
        try:
            model = await router.get_chat_model("chat")
        except Exception:
            # Fallback to the originally requested model if chat route is unavailable.
            if model_name:
                try:
                    model = await router.get_chat_model_by_name(model_name)
                except Exception:
                    model = await _fallback_to_first_available()
            else:
                try:
                    model = await router.get_chat_model(task_type)
                except Exception:
                    model = await _fallback_to_first_available()

    # 动态加载匹配工具，排除与内置工具同名的工具避免冲突
    builtin_tool_names = {t.name for t in TOOLS}
    dynamic_tools = []
    prompt_instructions = ""
    if query:
        try:
            matched_orm_tools = await match_tools(db, query)
            # 工具描述按上下文窗口预算注入（借鉴 Claude Code SkillTool，
            # 防提示词膨胀：列表只用于发现，完整 instructions 由 executor 调用时注入）
            actual_model = getattr(model, "model_name", None) or model_name
            prompt_instructions = inject_prompt_instructions(
                matched_orm_tools,
                context_window_tokens=get_context_window(actual_model),
            )
            dynamic_tools = [
                t for t in await load_matched_tools(db, query, session_id=session_id)
                if t.name not in builtin_tool_names
            ]
        except Exception as e:
            logging.warning(f"动态工具加载失败: {e}")

    # 会话粘性加载：历史轮次调用过的动态工具保持可用，避免追问（如“再改一下”）
    # 不命中关键词时，模型按上下文再次调用报 "not a valid tool"
    if session_id and checkpointer:
        try:
            loaded_names = builtin_tool_names | {t.name for t in dynamic_tools}
            sticky_ids = [
                n for n in await _collect_history_tool_names(checkpointer, session_id)
                if n not in loaded_names
            ][:_STICKY_TOOL_LIMIT]
            if sticky_ids:
                dynamic_tools.extend(
                    await load_tools_by_ids(db, sticky_ids, session_id=session_id)
                )
        except Exception as e:
            logging.warning(f"历史工具粘性加载失败: {e}")

    # 工具调用超时卸载（2026-08-18）：本会话内调用超时过的工具从本轮可用列表剔除，
    # 不再注入 system prompt，引导模型换其他工具（tool_timeout.record_tool_timeout 记录）
    excluded: set[str] = set()
    if session_id:
        from src.agent_tools.tool_timeout import timed_out_tools
        excluded = timed_out_tools(session_id)
        if excluded:
            logging.warning("会话 %s 超时卸载工具: %s", session_id, sorted(excluded))
            dynamic_tools = [t for t in dynamic_tools if t.name not in excluded]

    tools = [t for t in TOOLS if t.name not in excluded] + dynamic_tools
    system_prompt = _build_system_prompt(file_refs)
    if prompt_instructions:
        system_prompt += f"\n\n【动态工具指令】\n{prompt_instructions}"

    agent = create_react_agent(
        model=model,
        tools=tools,
        prompt=system_prompt,
        checkpointer=checkpointer,
    )
    return agent
