import json
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, Request, UploadFile, File, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.ext.asyncio import AsyncSession
from langchain_core.messages import HumanMessage, AIMessage, SystemMessage

from src.deps import get_db
from src.auth.dependencies import get_current_active_user
from src.config import settings
from src.graphs.agent import build_agent_graph, TOOLS
from src.db.models import User, Document, AgentSession
from src.utils.file_validation import validate_upload_file, validate_upload_size
from src.ontology import (
    classify_query_async,
    OntologyEngineCache,
    build_plan,
    run_plan_fsm_stream,
    load_fsm_state,
    QueryClass,
)
from src.context import (
    maybe_externalize_result,
    estimate_messages_tokens,
    calculate_warning_state,
    auto_compact_messages,
)
from src.context.tokens import get_blocking_limit
from src.context.compactor import (
    archive_pre_compact_messages,
    load_archived_messages,
)
from sqlalchemy import select

router = APIRouter()


# 可被识别为「生成产物」的扩展名白名单（用于递归扫描时过滤普通字符串）
_KNOWN_EXPORT_EXTS = {
    ".pdf", ".docx", ".xlsx", ".xls", ".pptx", ".ppt", ".doc",
    ".png", ".jpg", ".jpeg", ".webp", ".svg", ".gif", ".bmp",
    ".json", ".csv", ".txt", ".md", ".html", ".zip",
}


def _extract_generated_files(data: dict) -> tuple[list[dict], list[str]]:
    """Extract file paths from tool result data and convert to downloadable URLs.

    平台级产物收敛：除顶层 ``file_path`` / ``files`` / ``output_dir`` 快速路径外，
    递归扫描返回结构中的真实文件路径（字符串以已知产物扩展名结尾且形如路径）。
    仅放行位于 ``settings.exports_dir`` / ``settings.agent_uploads_dir`` 内的文件；
    疑似产物但无法下载（越界 / 不存在）的路径记入返回的 skipped 列表，
    供 SSE 事件携带 notice 提示，不再静默丢失。

    Returns:
        (files, skipped) — files 为 ``{name, url, size, type}`` 下载列表；
        skipped 为无法下载的原始路径列表。
    """
    import os as _os
    from pathlib import Path as _Path

    exports_root = _Path(settings.exports_dir).resolve()
    uploads_root = _Path(settings.agent_uploads_dir).resolve()
    allowed_roots = (exports_root, uploads_root)
    candidates: list[_Path] = []
    skipped: list[str] = []

    def _mark_skipped(raw: str) -> None:
        if raw and raw not in skipped:
            skipped.append(raw)

    # ---- 快速路径：顶层 file_path / files / output_dir ----
    fp = data.get("file_path")
    if isinstance(fp, str) and fp:
        candidates.append(_Path(fp))

    flist = data.get("files")
    if isinstance(flist, list):
        for f in flist:
            if isinstance(f, str) and f:
                candidates.append(_Path(f))

    od = data.get("output_dir")
    if isinstance(od, str) and od:
        od_path = _Path(od)
        if od_path.is_dir():
            try:
                for entry in sorted(od_path.iterdir()):
                    if entry.is_file():
                        candidates.append(entry)
            except OSError:
                pass
        else:
            _mark_skipped(od)

    # ---- 递归扫描：收集「看起来是文件路径」的字符串（深度受限，防止过深嵌套） ----
    def _looks_like_path(s: str) -> bool:
        if not s or len(s) < 4 or len(s) > 512:
            return False
        if _Path(s).suffix.lower() not in _KNOWN_EXPORT_EXTS:
            return False
        # 只接受「字符串整体就是路径」：绝对路径（/ 或 \ 开头、Windows 盘符）
        # 或 ./ ../ 相对路径。排除「说明文字 + 路径」的混合字符串（如
        # 「文件不存在: /data/xxx.png」），避免错误信息被误判为疑似产物。
        return (
            s.startswith(("/", "\\", "./", ".\\"))
            or _os.path.isabs(s)
        )

    def _walk(node, depth: int = 0) -> None:
        if depth > 3:
            return
        if isinstance(node, dict):
            for key, value in node.items():
                if isinstance(value, str):
                    if _looks_like_path(value):
                        candidates.append(_Path(value))
                elif isinstance(value, (dict, list)):
                    _walk(value, depth + 1)
        elif isinstance(node, list):
            for item in node:
                if isinstance(item, str):
                    if _looks_like_path(item):
                        candidates.append(_Path(item))
                elif isinstance(item, (dict, list)):
                    _walk(item, depth + 1)

    _walk(data)

    result: list[dict] = []
    seen: set[str] = set()

    # Guess MIME types
    _mime_map = {
        ".pdf": "application/pdf",
        ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.document",
        ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
        ".webp": "image/webp", ".svg": "image/svg+xml",
        ".json": "application/json", ".csv": "text/csv",
        ".txt": "text/plain", ".md": "text/markdown", ".html": "text/html",
    }
    import mimetypes as _mt

    for cand in candidates:
        try:
            resolved = cand.resolve()
        except OSError:
            _mark_skipped(str(cand))
            continue
        # Only serve files inside allowed roots
        rel_str = None
        for root in allowed_roots:
            try:
                rel = resolved.relative_to(root)
                rel_str = rel.as_posix()
                break
            except ValueError:
                continue
        if rel_str is None:
            _mark_skipped(str(cand))
            continue
        if not resolved.is_file():
            _mark_skipped(str(cand))
            continue
        if rel_str in seen:
            continue
        seen.add(rel_str)

        suffix = resolved.suffix.lower()
        mime = _mime_map.get(suffix) or _mt.guess_type(str(resolved))[0] or "application/octet-stream"

        try:
            size = resolved.stat().st_size
        except OSError:
            size = 0

        result.append({
            "name": resolved.name,
            "url": f"/api/v2/exports/{rel_str}",
            "size": size,
            "type": mime,
        })

    if skipped:
        import logging
        logging.getLogger(__name__).warning(
            f"工具结果中有 {len(skipped)} 个疑似产物路径无法下载（不在可下载目录或文件不存在）: {skipped[:5]}"
        )

    return result, skipped


async def _get_checkpointer(request: Request):
    saver = getattr(request.app.state, "checkpointer", None)
    if saver is None:
        raise HTTPException(status_code=503, detail="Agent checkpointer is not available")
    return saver


async def _repair_orphan_tool_calls(checkpointer, session_id: str) -> None:
    """清理 checkpoint 中「孤儿 tool_call」AIMessage（2026-08-19 修复）。

    场景：用户主动停止生成时，若恰好中断在「assistant 已发出 tool_call、
    但 ToolMessage 尚未写入 checkpoint」之间，checkpoint 会残留一条带
    tool_calls 而无对应 ToolMessage 的 AIMessage。重新发送时 LangGraph
    校验报「Found AIMessages with tool_calls that do not have a corresponding
    ToolMessage」，SSE 直接 error+final 结束（无回复）。

    修复：astream 前检查 checkpoint 消息，若存在孤儿 tool_call（其 id 没有
    匹配的 ToolMessage.tool_call_id），直接删除整个 checkpoint 线程——
    前端每轮全量发送纯文本历史，重建线程无损；自动压缩路径也调用
    adelete_thread，语义一致。
    """
    if checkpointer is None or not session_id:
        return
    import logging as _logging
    logger = _logging.getLogger(__name__)
    try:
        config = {"configurable": {"thread_id": session_id}}
        checkpoint = await checkpointer.aget(config)
        if not checkpoint:
            return
        channel_values = checkpoint.get("channel_values") or {}
        messages = channel_values.get("messages") or []
        if not messages:
            return
        # 收集所有已发出的 tool_call id 与已配对的 ToolMessage id
        call_ids = set()
        for m in messages:
            for tc in getattr(m, "tool_calls", None) or []:
                tc_id = tc.get("id") if isinstance(tc, dict) else getattr(tc, "id", None)
                if tc_id:
                    call_ids.add(tc_id)
        if not call_ids:
            return
        result_ids = set()
        for m in messages:
            rid = getattr(m, "tool_call_id", None)
            if rid:
                result_ids.add(rid)
        orphan = call_ids - result_ids
        if orphan:
            logger.warning(
                "会话 %s checkpoint 存在孤儿 tool_call（%s），删除线程重建（中断恢复）",
                session_id, sorted(orphan)[:5],
            )
            await checkpointer.adelete_thread(session_id)
    except Exception as e:
        logger.debug(f"孤儿 tool_call 清理失败（忽略）: {e}")


def _enrich_fsm_chunk(chunk: dict, session_id: str = "") -> dict:
    """为本体 FSM 的 tool_result 事件补充 generated_files 下载链接与 notice 提示。

    FSM 路径与 ReAct 路径共用同一套提取逻辑：本地函数工具（如 pdf_tools）
    在 result 中返回 file_path 时，前端据此渲染「生成文件」下载卡片；疑似产物
    无法下载时携带 notice 提示，避免前端静默缺失。
    大工具结果同时做分级落盘（preview_only + external_ref，见上下文管理方案）。
    """
    if isinstance(chunk, dict) and chunk.get("type") == "tool_result":
        data = chunk.get("data")
        if isinstance(data, dict):
            # FSM 路径：工具结果可能在 data.result 内
            result = data.get("result") if isinstance(data.get("result"), dict) else data
            generated_files, skipped = _extract_generated_files(result)
            chunk["generated_files"] = generated_files
            if skipped:
                chunk["notice"] = _build_download_notice(skipped)
            # 大工具结果分级落盘：大文本替换为 __external_ref__ + preview
            if isinstance(result, dict):
                new_result, external_ref = maybe_externalize_result(result, session_id)
                if external_ref:
                    chunk["preview_only"] = True
                    chunk["external_ref"] = external_ref
                    # content 同步替换为轻量提示，避免前端/DB 存储膨胀
                    chunk["content"] = (
                        f"[大工具结果已归档，共 {external_ref.get('size', 0)} 字节。"
                        f"完整内容：{external_ref.get('url', '')}]"
                    )
                    if isinstance(data.get("result"), dict):
                        chunk["data"] = {**data, "result": new_result}
                    else:
                        chunk["data"] = new_result
            # 提取批处理工具产生的 job_id（供工作区 tab 关联）
            job_id = data.get("job_id") or result.get("job_id")
            if job_id:
                chunk["job_id"] = job_id
    return chunk


def _build_download_notice(skipped: list[str]) -> str:
    """把无法下载的疑似产物路径组装成给用户的简短提示。"""
    if not skipped:
        return ""
    shown = skipped[0] if skipped else ""
    extra = f"等 {len(skipped)} 个" if len(skipped) > 1 else ""
    return (
        f"工具报告了文件路径 {shown}{extra}，但文件不在可下载目录或尚未生成，"
        "无法提供下载链接。请重试或联系管理员检查。"
    )


def _convert_raw_messages(messages_raw: list[dict]) -> tuple[list, str]:
    """把前端传来的原始消息（{role, content}）转为 LangChain 消息对象。

    Returns:
        (messages, query) — query 为最后一条 user 消息内容（用于工具匹配）。
    """
    messages = []
    query = ""
    for m in messages_raw:
        role = m.get("role", "user")
        content = m.get("content", "")
        if role == "user":
            messages.append(HumanMessage(content=content))
            query = content if isinstance(content, str) else ""
        elif role == "assistant":
            messages.append(AIMessage(content=content))
        elif role == "system":
            messages.append(SystemMessage(content=content))
    return messages, query


@router.post("/chat")
async def agent_chat(
    request: Request,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """Agent 流式对话 SSE endpoint。"""
    body = await request.json()
    messages_raw = body.get("messages", [])
    stream = body.get("stream", True)
    enable_tools = body.get("enableTools", False)
    model = body.get("model")
    # 本体 FSM 以 session_id 为键持久化状态（暂停/恢复）；前端应传 agent 会话 UUID，
    # 缺省时生成新 UUID（必须 ≤36 字符，适配 ontology_session_states.session_id）
    from src.db.models import generate_uuid
    session_id = body.get("sessionId") or generate_uuid()
    file_ids = body.get("fileIds", [])

    # Build file reference context for the system prompt
    file_refs: list[str] = []
    if file_ids:
        from sqlalchemy import select
        result = await db.execute(
            select(Document).where(
                Document.id.in_(file_ids),
                Document.user_id == current_user.id,
            )
        )
        docs = result.scalars().all()
        file_refs = []
        for idx, doc in enumerate(docs, start=1):
            file_type = doc.file_type or (doc.mime_type or "未知")
            file_refs.append(
                f"[文件{idx}] 文件名: {doc.filename} | 类型: {file_type} | 路径: {doc.file_path}"
            )

    # Convert raw messages to LangChain message objects
    messages, query = _convert_raw_messages(messages_raw)

    if not stream:
        # Non-streaming response
        import logging
        logger = logging.getLogger(__name__)
        try:
            checkpointer = await _get_checkpointer(request)
            agent = await build_agent_graph(db, model_name=model, checkpointer=checkpointer, file_refs=file_refs, query=query, session_id=session_id)
            config = {"configurable": {"thread_id": session_id}}
            result = await agent.ainvoke({"messages": messages}, config)
            return {"success": True, "data": result, "timestamp": datetime.utcnow().isoformat()}
        except Exception as e:
            logger.exception(f"Non-streaming agent chat failed: {e}")
            raise

    # Streaming response
    async def event_stream():
        checkpointer = await _get_checkpointer(request)
        # 绑定外层消息为 event_stream 局部变量：压缩分支会对 messages 重新赋值，
        # 若不在此绑定，Python 将 messages 视为 event_stream 局部变量，
        # 未触发压缩时访问会抛 UnboundLocalError（SSE 500）。
        stream_messages = messages
        stream_query = query

        # 先检查是否有等待用户输入的 FSM 状态，有则恢复
        fsm_ctx = await load_fsm_state(db, session_id)
        if fsm_ctx and fsm_ctx.status == "waiting_input":
            user_input = stream_query if stream_query else ""
            try:
                async for chunk in run_plan_fsm_stream(
                    db, session_id, user_input=user_input, model=None
                ):
                    yield f"data: {json.dumps(_enrich_fsm_chunk(chunk, session_id))}\n\n"
                return
            except Exception as e:
                import logging
                logging.getLogger(__name__).exception(f"FSM 恢复失败，降级到 ReAct: {e}")

        # 查询分类：复杂查询走本体驱动路径
        query_class, process_iri = await classify_query_async(stream_query, db)
        if query_class == QueryClass.COMPLEX and process_iri:
            try:
                from src.db.models import Ontology
                from sqlalchemy import select as sa_select

                first_file_path = ""
                if file_ids:
                    doc_result = await db.execute(
                        select(Document).where(
                            Document.id.in_(file_ids),
                            Document.user_id == current_user.id,
                        )
                    )
                    uploaded_docs = doc_result.scalars().all()
                    if uploaded_docs:
                        first_file_path = uploaded_docs[0].file_path
                ontology_namespace = process_iri.split("#")[0] if "#" in process_iri else process_iri
                rec = await db.execute(
                    sa_select(Ontology).where(Ontology.namespace == ontology_namespace)
                )
                ontology_record = rec.scalar_one_or_none()
                if ontology_record and ontology_record.file_path:
                    engine = await OntologyEngineCache.aget(
                        ontology_record.file_path, ontology_record.namespace
                    )
                    plan = build_plan(
                        query=stream_query,
                        process_iri=process_iri,
                        engine=engine,
                        initial_context={"file_path": first_file_path},
                    )
                    async for chunk in run_plan_fsm_stream(
                        db, session_id, plan=plan, model=None
                    ):
                        yield f"data: {json.dumps(_enrich_fsm_chunk(chunk, session_id))}\n\n"
                    return
            except Exception as e:
                import logging
                logging.getLogger(__name__).exception(f"本体驱动路径失败，降级到 ReAct: {e}")

        # ---- 上下文管理（三阶段，见 docs/上下文管理改造方案.md）----
        # 预算预警：估算即将发送给 LLM 的纯文本历史 token 数
        token_estimate = estimate_messages_tokens(messages_raw)
        warning = calculate_warning_state(token_estimate, model)
        if warning.get("level") != "ok":
            yield f"data: {json.dumps({'type': 'context_warning', **warning})}\n\n"

        # 自动压缩：估算 ≥ 阈值时生成摘要并重建输入消息
        compact_result = await auto_compact_messages(
            messages_raw, db, session_id, model_name=model,
        )
        if compact_result:
            # 压缩前原始消息落盘归档（方案 B；与手动压缩一致；失败不影响压缩）
            archive_pre_compact_messages(
                session_id,
                messages_raw,
                compacted_count=compact_result.get("compacted_count", 0),
            )
            # 重建 checkpoint 线程：前端每次全量发送消息，旧 checkpoint 中的
            # 历史为冗余追加（add_messages 会无限膨胀）；压缩后删除旧线程，
            # 下一次 astream 以「摘要 + 最近 N 轮」为新起点重建。
            try:
                await checkpointer.adelete_thread(session_id)
            except Exception as e:
                import logging
                logging.getLogger(__name__).debug(f"删除旧 checkpoint 线程失败（忽略）: {e}")
            yield f"data: {json.dumps({'type': 'compaction', **{k: v for k, v in compact_result.items() if k != 'compacted_messages'}})}\n\n"
            # 用压缩后的消息重建 LangChain 消息对象；query 保持原始（当前轮用户消息）
            stream_messages, _ = _convert_raw_messages(compact_result["compacted_messages"])
            # 压缩成功后估算以压缩后为基准（token_after）
            token_estimate = compact_result.get("token_after") or token_estimate

        # 阻塞硬停（Claude Code blockingLimit 语义）：超过硬上限且压缩未使其回落到
        # 安全区 → 阻止干活（返回 error），避免 prompt_too_long 空耗。
        # 压缩成功（token_after 远低于阈值）则不受影响，继续干活。
        blocking_limit = get_blocking_limit(model)
        if token_estimate >= blocking_limit:
            logging.getLogger(__name__).warning(
                "会话 %s 上下文达阻塞阈值（%d ≥ %d），阻止干活，请手动压缩或清理",
                session_id, token_estimate, blocking_limit,
            )
            yield f"data: {json.dumps({'type': 'error', 'message': '上下文已满（达到模型承载上限），无法继续处理。请先压缩或清理本会话后再提问。'})}\n\n"
            yield f"data: {json.dumps({'type': 'final', 'content': ''})}\n\n"
            return

        agent = await build_agent_graph(
            db,
            model_name=model,
            checkpointer=checkpointer,
            file_refs=file_refs,
            query=stream_query,
            session_id=session_id,
        )
        config = {"configurable": {"thread_id": session_id}}

        # 中断恢复修复（2026-08-19）：主动停止生成可能残留孤儿 tool_call
        # （AIMessage 有 tool_calls 但无对应 ToolMessage），LangGraph 校验会直接
        # error+final 结束。astream 前清理，保证重发能正常继续。
        await _repair_orphan_tool_calls(checkpointer, session_id)

        # 同一工具调用在 stream_mode="messages" 下会随参数分片多次出现，
        # 按 tool_call id 去重，避免前端收到重复的「调用工具」事件
        seen_tool_call_ids: set = set()

        try:
            async for msg, metadata in agent.astream(
                {"messages": stream_messages},
                config,
                stream_mode="messages",
            ):
                # Tool call from assistant
                if getattr(msg, "tool_calls", None):
                    for tc in msg.tool_calls:
                        tc_id = tc.get("id") or ""
                        tc_name = tc.get("name") or ""
                        if tc_id and tc_id in seen_tool_call_ids:
                            continue  # 同 id 的参数增量分片
                        if not tc_id and not tc_name:
                            continue  # 无 id 无 name 的增量分片（第一片之后）
                        if tc_id:
                            seen_tool_call_ids.add(tc_id)
                        else:
                            # 罕见：无 id 但有 name，按 name 去重兜底
                            if tc_name in seen_tool_call_ids:
                                continue
                            seen_tool_call_ids.add(tc_name)
                        chunk = json.dumps({
                            "type": "tool_call",
                            "content": f"调用工具: {tc_name or tc.get('name', '')}",
                            "data": tc,
                        })
                        yield f"data: {chunk}\n\n"
                    continue

                # Tool execution result
                if msg.type == "tool":
                    content = msg.content if isinstance(msg.content, str) else json.dumps(msg.content)
                    # Try to keep structured data for frontend rendering
                    data = None
                    try:
                        data = json.loads(content) if isinstance(content, str) else content
                    except Exception:
                        data = None

                    # Auto-detect generated files in tool result and inject download URLs.
                    # Local-function tools return dicts with file_path / files / output_dir.
                    generated_files: list = []
                    notice = ""
                    job_id: str | None = None
                    if isinstance(data, dict):
                        generated_files, skipped = _extract_generated_files(data)
                        if skipped:
                            notice = _build_download_notice(skipped)
                        # 提取批处理工具产生的 job_id（供 SOLA's Computer 工作区 tab 关联）
                        job_id = data.get("job_id")
                        if not job_id and isinstance(data.get("result"), dict):
                            job_id = data["result"].get("job_id")
                        # 大工具结果分级落盘：大文本替换为 __external_ref__ + preview
                        # （在产物提取之后执行，避免影响 _extract_generated_files）
                        data, external_ref = maybe_externalize_result(data, session_id)

                    payload: dict = {
                        "type": "tool_result",
                        "content": content,
                        "data": data,
                        "generated_files": generated_files,
                        # LangChain ToolMessage 自带 tool_call_id，前端据此把
                        # tool_call 从「执行中」配对为「完成」（此前缺失导致永不结束）
                        "tool_call_id": getattr(msg, "tool_call_id", None),
                    }
                    if external_ref:
                        payload["preview_only"] = True
                        payload["external_ref"] = external_ref
                        # content 同步替换为轻量提示，避免前端/DB 存储膨胀
                        payload["content"] = (
                            f"[大工具结果已归档，共 {external_ref.get('size', 0)} 字节。"
                            f"完整内容：{external_ref.get('url', '')}]"
                        )
                    if job_id:
                        payload["job_id"] = job_id
                    if notice:
                        payload["notice"] = notice
                    chunk = json.dumps(payload)
                    yield f"data: {chunk}\n\n"
                    continue

                # Regular assistant content
                if hasattr(msg, "content") and msg.content:
                    chunk = json.dumps({"type": "content", "content": str(msg.content)})
                    yield f"data: {chunk}\n\n"

            # Send done marker
            yield f"data: {json.dumps({'type': 'final'})}\n\n"
        except Exception as e:
            yield f"data: {json.dumps({'type': 'error', 'content': str(e)})}\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
        },
    )


@router.post("/compact")
async def compact_agent_session(
    request: Request,
    body: dict,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """手动压缩 Agent 会话（上下文管理第三阶段）。

    从 agent_sessions 表加载该会话消息 → 排除 tool 消息（与前端发送给 LLM 的
    conversation 口径一致）→ 估算 token → 调用 summarize 路由生成结构化摘要 →
    构造压缩后消息列表（摘要 + 最近 N 轮原文）→ 重建 checkpoint 线程。

    请求体：{"sessionId": "…", "instructions": "可选压缩关注点"}
    响应：{"summary", "compacted_count", "kept_count", "token_before", "token_after"}
    """
    import logging
    logger = logging.getLogger(__name__)

    from src.context.compactor import (
        generate_compact_summary,
        build_compressed_messages,
    )
    from src.context.tokens import estimate_messages_tokens

    session_id = body.get("sessionId") or ""
    instructions = body.get("instructions")
    if not session_id:
        raise HTTPException(status_code=400, detail="sessionId 必填")

    result = await db.execute(
        select(AgentSession).where(
            AgentSession.id == session_id,
            AgentSession.user_id == current_user.id,
        )
    )
    session = result.scalar_one_or_none()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    stored_messages = session.messages or []
    # 与前端 conversation 口径一致：排除 tool 消息、压缩边界与归档折叠条
    raw_messages = [
        {"role": m.get("role", "user"), "content": m.get("content", "")}
        for m in stored_messages
        if isinstance(m, dict)
        and m.get("role") != "tool"
        and m.get("type") not in ("compact_boundary", "archived_boundary")
        and isinstance(m.get("content"), str)
        and m.get("content")
    ]
    if not raw_messages:
        raise HTTPException(status_code=400, detail="没有可压缩的消息")

    token_before = estimate_messages_tokens(raw_messages)
    try:
        summary = await generate_compact_summary(
            raw_messages, db, instructions=instructions, model_name=None
        )
    except Exception as e:
        logger.exception(f"手动压缩摘要生成失败: {e}")
        raise HTTPException(status_code=502, detail=f"压缩摘要生成失败: {e}")

    compacted = build_compressed_messages(raw_messages, summary)
    token_after = estimate_messages_tokens(compacted)

    # 压缩前原始消息落盘归档（方案 B：前端折叠展示 + 后台可回看；失败不影响压缩）
    archive_pre_compact_messages(
        session_id,
        raw_messages,
        compacted_count=len(raw_messages) - len(compacted) + 1,
    )

    # 重建 checkpoint 线程（失败不影响压缩结果，下次 astream 会重建）
    try:
        checkpointer = await _get_checkpointer(request)
        await checkpointer.adelete_thread(session_id)
    except Exception as e:
        logger.debug(f"手动压缩删除 checkpoint 线程失败（忽略）: {e}")

    return {
        "success": True,
        "data": {
            "summary": summary,
            "compacted_count": len(raw_messages) - len(compacted) + 1,
            "kept_count": len(compacted) - 1,
            "token_before": token_before,
            "token_after": token_after,
        },
        "timestamp": datetime.utcnow().isoformat(),
    }


@router.get("/sessions/{session_id}/compacted-history")
async def get_compacted_history(
    session_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """读取该会话压缩前的原始消息归档（方案 B：前端折叠展开的数据源）。

    会话归属校验（与 compact 一致）；无归档返回空结构（前端折叠条隐藏）。
    """
    result = await db.execute(
        select(AgentSession).where(
            AgentSession.id == session_id,
            AgentSession.user_id == current_user.id,
        )
    )
    session = result.scalar_one_or_none()
    if not session:
        raise HTTPException(status_code=404, detail="Session not found")

    archived = load_archived_messages(session_id)
    return {
        "success": True,
        "data": {
            "session_id": session_id,
            "archived": archived,  # None 或 {archived_at, compacted_count, messages}
        },
        "timestamp": datetime.utcnow().isoformat(),
    }


def _compute_file_hash(content: bytes) -> str:
    import hashlib
    return hashlib.sha256(content).hexdigest()


async def _find_existing_agent_file(db, user_id: str, file_hash: str) -> Optional[Document]:
    if not file_hash:
        return None
    result = await db.execute(
        select(Document).where(
            Document.user_id == user_id,
            Document.file_hash == file_hash,
            Document.source == "agent_chat",
        ).order_by(Document.created_at.desc()).limit(1)
    )
    doc = result.scalar_one_or_none()
    # 幽灵引用防护：去重命中但物理文件已丢失（清理任务/卷迁移等）时视为未上传，
    # 让调用方重新保存文件，避免复用旧 file_path 导致工具报「文件不存在」。
    if doc is not None:
        import os as _os
        if not _os.path.exists(doc.file_path):
            import logging
            logging.getLogger(__name__).warning(
                f"去重命中但物理文件已不存在，忽略该记录并重新保存: {doc.file_path} (doc={doc.id})"
            )
            return None
    return doc


@router.post("/upload")
async def upload_agent_files(
    files: list[UploadFile] = File(...),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """上传 Agent 聊天文件，保存到独立目录，不进入文档中心。"""
    import os
    import uuid

    os.makedirs(settings.agent_uploads_dir, exist_ok=True)

    uploaded = []
    for file in files:
        validate_upload_file(file)
        content = await file.read()
        validate_upload_size(content)
        ext = os.path.splitext(file.filename or "")[1]
        file_hash = _compute_file_hash(content)

        # Deduplicate within agent_chat source
        existing = await _find_existing_agent_file(db, current_user.id, file_hash)
        if existing:
            uploaded.append({"id": existing.id, "filename": existing.filename, "filePath": existing.file_path})
            continue

        unique_name = f"{uuid.uuid4().hex}{ext}"
        file_path = os.path.join(settings.agent_uploads_dir, unique_name)

        with open(file_path, "wb") as f:
            f.write(content)

        doc = Document(
            user_id=current_user.id,
            filename=file.filename or unique_name,
            file_path=file_path,
            file_size=len(content),
            file_type=ext.lower().replace(".", "").upper() or "UNKNOWN",
            mime_type=file.content_type,
            file_hash=file_hash,
            source="agent_chat",
        )
        db.add(doc)
        await db.commit()
        await db.refresh(doc)
        uploaded.append({"id": doc.id, "filename": doc.filename, "filePath": doc.file_path})

    return {"success": True, "data": uploaded, "timestamp": datetime.utcnow().isoformat()}


@router.get("/tools")
async def list_tools(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """列出当前用户可见且已启用的 Agent 工具。

    供智能助手「可用工具」弹窗和前端展示使用。
    """
    from src.agent_tools.registry import list_active_tools

    tools = await list_active_tools(db)
    result = []
    for t in tools:
        # 非 admin 用户只能看到 owner_role 为空或匹配自己角色的工具
        if current_user.role != "admin" and t.owner_role and t.owner_role != current_user.role:
            continue
        # 本体专属工具不在对话工具弹窗展示（仅本体 FSM 按 tool_id 调用）
        if getattr(t, "scope", None) == "ontology":
            continue
        result.append({
            "tool_id": t.tool_id,
            "name": t.name,
            "domain": t.domain,
            "description": t.description,
            "implementation_type": t.implementation_type,
            "parameters": t.parameters,
            "status": t.status,
            "is_builtin": t.is_builtin,
            "priority": t.priority,
        })
    return {"success": True, "data": result, "timestamp": datetime.utcnow().isoformat()}
