"""执行计划执行器。

按顺序执行计划中的每个步骤，调用已有的 Agent 工具执行器，并以 SSE
chunk 的形式流式输出中间状态。
"""

import json
import logging
from typing import Any, AsyncGenerator, Optional

from sqlalchemy.ext.asyncio import AsyncSession

from src.agent_tools import execute_tool, get_tool
from src.ontology.planner import render_step_parameters
from src.ontology.retry import run_with_retry

logger = logging.getLogger(__name__)


async def execute_plan_stream(
    db: AsyncSession,
    plan: dict[str, Any],
    model: Optional[Any] = None,
) -> AsyncGenerator[dict, None]:
    """流式执行计划，生成 SSE 消息字典。

    输出消息类型：
    - content: 计划阶段说明文本
    - tool_call: 步骤开始
    - tool_result: 步骤结果摘要
    - final: 执行完成
    - error: 执行异常
    """
    context = dict(plan.get("context") or {})
    steps = plan.get("steps", [])

    if not steps:
        yield {"type": "error", "content": "执行计划为空"}
        return

    yield {
        "type": "content",
        "content": f"检测到复杂业务流程，已生成本体驱动执行计划（共 {len(steps)} 步）。\n",
    }

    for step in steps:
        step_id = step.get("step_id", 0)
        step_name = step.get("name", f"步骤 {step_id}")
        tool_id = step.get("tool")
        description = step.get("description", "")
        output_var = step.get("output_var", f"step_{step_id}_output")

        yield {
            "type": "content",
            "content": f"\n**步骤 {step_id}**：{description}\n",
        }

        if not tool_id:
            yield {"type": "error", "content": f"步骤 {step_id} 未配置工具"}
            continue

        tool = await get_tool(db, tool_id)
        if not tool:
            yield {"type": "error", "content": f"工具 {tool_id} 不存在或不可用"}
            continue

        params, unresolved = render_step_parameters(
            step.get("parameter_template", {}), context
        )
        if unresolved:
            yield {
                "type": "error",
                "content": f"步骤 {step_id} 缺少必要上下文变量: {', '.join(unresolved)}",
            }
            continue

        # tool_call 提示
        yield {
            "type": "tool_call",
            "content": f"调用工具: {tool.name}",
            # exec_id = 工具:步骤（剧本内唯一），同工具多步骤可区分
            "data": {"name": tool.name, "tool_id": tool_id, "exec_id": f"{tool_id}:{step_id}", "parameters": params},
        }

        try:
            result = await run_with_retry(
                execute_tool,
                tool,
                params,
                context=context,
                model=model,
                max_attempts=2,
                delay=0.5,
                backoff=1.5,
                exceptions=(Exception,),
            )
        except Exception as e:
            logger.exception(f"步骤 {step_id} 执行失败: {e}")
            yield {"type": "error", "content": f"步骤 {step_id} 执行失败: {e}"}
            continue

        # 提取便于下游使用的输出值
        extracted = _extract_output(result)
        context[output_var] = extracted

        # tool_result 摘要
        summary = _summarize_result(result)
        yield {
            "type": "tool_result",
            "content": summary,
            "data": {"step": step_id, "output_var": output_var, "result": result},
            # 与 tool_call 事件的 data.exec_id 对应
            "tool_call_id": f"{tool_id}:{step_id}",
        }

    # 最终结果
    final_output = context.get("review_result") or context.get(
        f"step_{len(steps)}_output"
    )
    if final_output:
        yield {
            "type": "content",
            "content": f"\n---\n\n**最终结果**：\n\n{final_output}\n",
        }

    yield {"type": "final"}


def _extract_output(result: Any) -> Any:
    """从工具结果中提取最有价值的下游输入。"""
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
    """生成工具结果摘要，用于前端展示。"""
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
