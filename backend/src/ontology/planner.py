"""基于本体检索结果生成结构化执行计划。"""

import json
import logging
from typing import Any, Optional

from src.ontology.engine import OntologyEngine

logger = logging.getLogger(__name__)


def build_plan(
    query: str,
    process_iri: str,
    engine: OntologyEngine,
    initial_context: Optional[dict] = None,
) -> dict[str, Any]:
    """根据本体流程定义生成执行计划。

    Args:
        query: 用户原始查询
        process_iri: 命中的 ReviewProcess IRI
        engine: 已加载的本体引擎
        initial_context: 初始上下文变量，如上传文件路径

    Returns:
        结构化执行计划 JSON
    """
    steps = engine.get_process_steps(process_iri)
    if not steps:
        raise ValueError(f"未从本体流程 {process_iri} 中检索到任何步骤")

    plan_steps = []
    for idx, step in enumerate(steps, start=1):
        plan_steps.append({
            "step_id": idx,
            "name": step["step_name"],
            "description": step["description"],
            "action": step.get("action", "tool"),
            "tool": step["tool"],
            "parameter_template": step["parameter_template"],
            "output_var": step["output_var"],
            "form_type": step.get("form_type"),
            "options": step.get("options", []),
            "validation": step.get("validation", {}),
        })

    return {
        "plan_id": f"plan_{datetime_now_compact()}",
        "triggered_by": query,
        "process_iri": process_iri,
        "execution_mode": "sequential",
        "context": initial_context or {},
        "steps": plan_steps,
    }


def datetime_now_compact() -> str:
    """生成紧凑时间字符串，用于 plan_id。"""
    from datetime import datetime
    return datetime.utcnow().strftime("%Y%m%d_%H%M%S_%f")


def render_step_parameters(
    parameter_template: dict,
    context: dict,
) -> tuple[dict, list[str]]:
    """将参数模板中的 {{var}} 占位符替换为上下文值。

    支持 {{var}} 与 {{var.key1.key2}}（JSON 路径提取：context 值若为 JSON
    字符串则自动解析后逐层取键，供批处理工具传递 job_id 等结构字段使用）。

    Returns:
        (渲染后的参数, 未解析的占位符列表)
    """
    import re

    rendered = {}
    unresolved = []

    def _resolve(var: str):
        """返回 (值, 是否解析成功)。支持 var.key1.key2 点路径。"""
        parts = var.split(".")
        if parts[0] not in context:
            return None, False
        val = context[parts[0]]
        if isinstance(val, str):
            try:
                val = json.loads(val)
            except Exception:
                pass
        for p in parts[1:]:
            if isinstance(val, dict):
                val = val.get(p)
                if val is None:
                    return None, False  # 路径键不存在，视为未解析
            else:
                return None, False  # 路径中断，视为未解析
        return val, True

    for key, value in parameter_template.items():
        if isinstance(value, str):
            placeholders = re.findall(r"\{\{\s*([a-zA-Z0-9_.]+)\s*\}\}", value)
            if not placeholders:
                rendered[key] = value
                continue

            # 目前只支持单个占位符完整替换；多个占位符拼接留作后续扩展
            if len(placeholders) == 1 and value.strip() == f"{{{{{placeholders[0]}}}}}":
                var = placeholders[0]
                val, ok = _resolve(var)
                if ok:
                    rendered[key] = val
                else:
                    unresolved.append(var)
                    rendered[key] = value
            else:
                new_value = value
                for var in placeholders:
                    val, ok = _resolve(var)
                    if ok:
                        new_value = new_value.replace(f"{{{{{var}}}}}", str(val))
                    else:
                        unresolved.append(var)
                rendered[key] = new_value
        else:
            rendered[key] = value

    return rendered, unresolved
