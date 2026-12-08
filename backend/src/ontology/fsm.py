"""本体驱动计划的状态机执行器。

支持顺序执行工具步骤，并在遇到 user_input 步骤时暂停，持久化状态等待用户回复。
"""

import asyncio
import json
import logging
import time
from dataclasses import dataclass, field
from typing import Any, AsyncGenerator, Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.db.models import OntologySessionState, AgentTool
from src.agent_tools.executor import execute_tool
from src.ontology.metrics import get_metrics
from src.ontology.planner import render_step_parameters
from src.ontology.concurrency import get_session_lock
from src.ontology.retry import run_with_retry

logger = logging.getLogger(__name__)

@dataclass
class FSMContext:
    plan: dict[str, Any]
    current_step_index: int = 0
    context: dict[str, Any] = field(default_factory=dict)
    status: str = "running"  # running | waiting_input | completed | error
    waiting_for: Optional[dict] = None

    def to_dict(self) -> dict:
        return {
            "plan": self.plan,
            "current_step_index": self.current_step_index,
            "context": self.context,
            "status": self.status,
            "waiting_for": self.waiting_for,
        }

    @classmethod
    def from_dict(cls, data: dict) -> "FSMContext":
        return cls(
            plan=data.get("plan", {}),
            current_step_index=data.get("current_step_index", 0),
            context=data.get("context", {}),
            status=data.get("status", "running"),
            waiting_for=data.get("waiting_for"),
        )


async def load_fsm_state(db: AsyncSession, session_id: str) -> Optional[FSMContext]:
    """从数据库加载 FSM 状态。"""
    result = await db.execute(
        select(OntologySessionState).where(OntologySessionState.session_id == session_id)
    )
    row = result.scalar_one_or_none()
    if not row:
        return None
    return FSMContext.from_dict(row.context)


async def save_fsm_state(
    db: AsyncSession,
    session_id: str,
    ctx: FSMContext,
) -> None:
    """保存 FSM 状态到数据库。"""
    result = await db.execute(
        select(OntologySessionState).where(OntologySessionState.session_id == session_id)
    )
    row = result.scalar_one_or_none()
    if row:
        row.state = ctx.status
        row.context = ctx.to_dict()
    else:
        row = OntologySessionState(
            session_id=session_id,
            state=ctx.status,
            context=ctx.to_dict(),
        )
        db.add(row)
    await db.commit()


async def clear_fsm_state(db: AsyncSession, session_id: str) -> None:
    """清除会话的 FSM 状态。"""
    result = await db.execute(
        select(OntologySessionState).where(OntologySessionState.session_id == session_id)
    )
    row = result.scalar_one_or_none()
    if row:
        await db.delete(row)
        await db.commit()


async def _run_plan_fsm_stream_impl(
    db: AsyncSession,
    session_id: str,
    plan: Optional[dict[str, Any]] = None,
    user_input: Optional[Any] = None,
    model: Optional[Any] = None,
) -> AsyncGenerator[dict, None]:
    """运行或恢复计划状态机，流式输出执行过程。

    流程：
    1. 若数据库中已有该 session 的状态且用户提供了输入，则恢复并继续。
    2. 若没有状态但提供了 plan，则初始化新状态。
    3. 顺序执行步骤；遇到 user_input 时暂停并持久化状态。
    """
    start_time = time.time()
    get_metrics().inc("fsm_started")
    logger.info(f"FSM start session={session_id} plan_provided={plan is not None} user_input_provided={user_input is not None}")

    ctx = await load_fsm_state(db, session_id)

    if ctx is None:
        if plan is None:
            yield {"type": "error", "content": "未找到执行计划且未提供新计划"}
            return
        ctx = FSMContext(plan=plan, context=dict(plan.get("context") or {}))
    else:
        # 恢复等待输入的状态
        if ctx.status == "waiting_input" and user_input is not None:
            if ctx.waiting_for:
                output_var = ctx.waiting_for.get("output_var")
                if output_var:
                    ctx.context[output_var] = user_input
            ctx.current_step_index += 1
            ctx.status = "running"
            ctx.waiting_for = None
        elif ctx.status in ("completed", "error"):
            await clear_fsm_state(db, session_id)
            yield {"type": "error", "content": f"当前会话已处于 {ctx.status} 状态，请重新开始"}
            return

    steps = ctx.plan.get("steps", [])
    total = len(steps)

    if not steps:
        yield {"type": "error", "content": "执行计划为空"}
        ctx.status = "error"
        await save_fsm_state(db, session_id, ctx)
        return

    if ctx.current_step_index == 0:
        yield {
            "type": "content",
            "content": f"检测到复杂业务流程，已生成本体驱动执行计划（共 {total} 步）。\n",
        }

    while ctx.current_step_index < total:
        step = steps[ctx.current_step_index]
        step_id = step.get("step_id", ctx.current_step_index + 1)
        action = step.get("action", "tool")

        if action == "user_input":
            get_metrics().inc("fsm_waiting_input")
            ctx.status = "waiting_input"
            ctx.waiting_for = {
                "step_id": step_id,
                "output_var": step.get("output_var", f"step_{step_id}_input"),
                "form_type": step.get("form_type", "text"),
                "question": step.get("description", "请补充信息"),
                "options": step.get("options", []),
                "validation": step.get("validation", {}),
            }
            await save_fsm_state(db, session_id, ctx)
            yield {
                "type": "form",
                "form_id": f"form_{session_id}_{step_id}",
                **ctx.waiting_for,
            }
            return

        # 工具步骤
        description = step.get("description", "")
        yield {
            "type": "content",
            "content": f"\n**步骤 {step_id}**：{description}\n",
        }

        tool_id = step.get("tool")
        if not tool_id:
            yield {"type": "error", "content": f"步骤 {step_id} 未配置工具"}
            ctx.current_step_index += 1
            continue

        tool = await get_tool(db, tool_id)
        if not tool:
            yield {"type": "error", "content": f"工具 {tool_id} 不存在或不可用"}
            ctx.current_step_index += 1
            continue

        params, unresolved = render_step_parameters(
            step.get("parameter_template", {}), ctx.context
        )
        if unresolved:
            yield {
                "type": "error",
                "content": f"步骤 {step_id} 缺少必要上下文变量: {', '.join(unresolved)}",
            }
            ctx.status = "error"
            await save_fsm_state(db, session_id, ctx)
            return

        yield {
            "type": "tool_call",
            "content": f"调用工具: {tool.name}",
            # exec_id = 工具:步骤（剧本内唯一），同一工具多步骤（如批量解析+失败重试
            # 都用 batch_parse）也能在前端区分成独立条目
            "data": {"name": tool.name, "tool_id": tool_id, "exec_id": f"{tool_id}:{step_id}", "parameters": params},
        }

        try:
            # 心跳改造（计划 v2.0 §9）：批处理工具可能耗时数分钟，期间 SSE 无事件
            # 会触发前端 300s 静默中断。用 asyncio.wait 竞速：工具协程 vs 心跳 ticker，
            # 心跳到达时 yield 一个 content chunk 保活 SSE 流。秒级工具不触发心跳，
            # 既有 3 个本体（合同/采购/PPT）行为不变。
            from src.config import settings as _settings

            exec_task = asyncio.create_task(
                run_with_retry(
                    execute_tool,
                    tool,
                    params,
                    context=ctx.context,
                    model=model,
                    max_attempts=2,
                    delay=0.5,
                    backoff=1.5,
                    exceptions=(Exception,),
                )
            )
            while not exec_task.done():
                done, _ = await asyncio.wait(
                    {exec_task}, timeout=_settings.fsm_heartbeat_interval
                )
                if not done:
                    yield {
                        "type": "content",
                        "content": "⏳ 任务执行中，请稍候…\n",
                    }
            result = exec_task.result()
        except Exception as e:
            logger.exception(f"步骤 {step_id} 执行失败: {e}")
            get_metrics().inc("fsm_failed")
            yield {"type": "error", "content": f"步骤 {step_id} 执行失败: {e}"}
            ctx.status = "error"
            await save_fsm_state(db, session_id, ctx)
            return

        ctx.context[step.get("output_var", f"step_{step_id}_output")] = _extract_output(result)

        yield {
            "type": "tool_result",
            "content": _summarize_result(result),
            "data": {"step": step_id, "output_var": step.get("output_var"), "result": result},
            # 与 tool_call 事件的 data.exec_id 对应，供前端把该步骤置为完成
            "tool_call_id": f"{tool_id}:{step_id}",
        }

        ctx.current_step_index += 1
        await save_fsm_state(db, session_id, ctx)

    # 执行完成
    ctx.status = "completed"
    ctx.waiting_for = None
    await save_fsm_state(db, session_id, ctx)
    get_metrics().inc("fsm_completed")
    logger.info(f"FSM completed session={session_id} steps={total} duration_ms={int((time.time() - start_time) * 1000)}")

    final_output = ctx.context.get("review_result") or ctx.context.get(
        f"step_{total}_output"
    )
    if final_output:
        yield {
            "type": "content",
            "content": f"\n---\n\n**最终结果**：\n\n{final_output}\n",
        }

    yield {"type": "final"}


async def run_plan_fsm_stream(
    db: AsyncSession,
    session_id: str,
    plan: Optional[dict[str, Any]] = None,
    user_input: Optional[Any] = None,
    model: Optional[Any] = None,
) -> AsyncGenerator[dict, None]:
    """带 session 级并发锁的 FSM 执行入口。"""
    lock = get_session_lock(session_id)
    if lock.locked():
        yield {
            "type": "error",
            "content": "当前会话正在执行中，请等待上一步完成后再操作",
        }
        return
    async with lock:
        async for chunk in _run_plan_fsm_stream_impl(db, session_id, plan, user_input, model):
            yield chunk


async def get_tool(db: AsyncSession, tool_id: str) -> Optional[AgentTool]:
    """从数据库加载 AgentTool。"""
    from src.agent_tools.registry import get_tool as _get_tool
    return await _get_tool(db, tool_id)


def _extract_output(result: Any) -> Any:
    if isinstance(result, dict):
        if "text" in result:
            return result["text"]
        if "result" in result:
            return result["result"]
        if "answer" in result:
            return result["answer"]
        return json.dumps(result, ensure_ascii=False, default=str)
    return result


def _summarize_result(result: Any, max_len: int = 300) -> str:
    text = ""
    if isinstance(result, dict):
        if "text" in result:
            text = str(result["text"])
        elif "result" in result:
            text = str(result["result"])
        else:
            text = json.dumps(result, ensure_ascii=False, default=str)
    else:
        text = str(result)
    if len(text) > max_len:
        text = text[:max_len] + "..."
    return text
