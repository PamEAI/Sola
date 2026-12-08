"""Agent 工具管理接口。"""

import json
import re
from datetime import datetime
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.deps import get_db
from src.auth.dependencies import get_current_active_user, require_admin
from src.db.models import AgentTool, User
from src.agent_tools import match_tools, execute_tool, get_tool
from src.agent_tools.registry import create_or_update_tool, list_active_tools
from src.agent_tools.templates import get_builtin_templates, get_template_by_id
from src.models.router import ModelRouter
from src.tools._model_resolver import get_chat_model_for_task
from langchain_core.messages import SystemMessage, HumanMessage

router = APIRouter()


class ToolCreateRequest(BaseModel):
    tool_id: str = Field(..., min_length=1, max_length=50)
    name: str = Field(..., min_length=1, max_length=100)
    domain: Optional[str] = Field(None, max_length=50)
    sub_domain: Optional[str] = Field(None, max_length=50)
    tags: Optional[list] = None
    trigger_keywords: str = Field(..., min_length=1)
    trigger_patterns: Optional[list] = None
    description: str = Field(..., min_length=1)
    when_to_use: Optional[str] = None
    examples: Optional[list] = None
    variables: Optional[list] = None
    instructions: Optional[str] = None
    implementation_type: str = Field(default="prompt")
    model_override: Optional[str] = Field(None, max_length=255)
    parameters: Optional[dict] = None
    response_schema: Optional[dict] = None
    runtime_config: Optional[dict] = None
    status: str = Field(default="active")
    priority: int = Field(default=0)
    version: str = Field(default="1.0.0")
    owner_role: Optional[str] = Field(None, max_length=50)
    task_type: Optional[str] = Field(None, max_length=50)
    scope: Optional[str] = Field(None, max_length=20, description="作用域：general 通用 / ontology 本体专属")
    bound_ontology: Optional[str] = Field(None, max_length=255, description="本体专属工具归属的本体命名空间")
    auto_create_route: bool = Field(default=False)
    icon: Optional[str] = Field(None, max_length=50)
    color: Optional[str] = Field(None, max_length=50)


class ToolUpdateRequest(BaseModel):
    name: Optional[str] = Field(None, max_length=100)
    domain: Optional[str] = Field(None, max_length=50)
    sub_domain: Optional[str] = Field(None, max_length=50)
    tags: Optional[list] = None
    trigger_keywords: Optional[str] = None
    trigger_patterns: Optional[list] = None
    description: Optional[str] = None
    when_to_use: Optional[str] = None
    examples: Optional[list] = None
    variables: Optional[list] = None
    instructions: Optional[str] = None
    implementation_type: Optional[str] = None
    model_override: Optional[str] = Field(None, max_length=255)
    parameters: Optional[dict] = None
    response_schema: Optional[dict] = None
    runtime_config: Optional[dict] = None
    status: Optional[str] = None
    priority: Optional[int] = None
    version: Optional[str] = None
    owner_role: Optional[str] = Field(None, max_length=50)
    task_type: Optional[str] = Field(None, max_length=50)
    scope: Optional[str] = Field(None, max_length=20)
    bound_ontology: Optional[str] = Field(None, max_length=255)
    icon: Optional[str] = Field(None, max_length=50)
    color: Optional[str] = Field(None, max_length=50)


class MatchRequest(BaseModel):
    query: str = Field(..., min_length=1)
    domain_hint: Optional[str] = None
    top_k: int = Field(default=5, ge=1, le=20)


class MatchResponse(BaseModel):
    tool_id: str
    name: str
    description: str
    priority: int
    score: int = 0
    match_reason: str = ""


class GenerateToolRequest(BaseModel):
    description: str = Field(..., min_length=1, description="用户用自然语言描述想要的工具")
    domain_hint: Optional[str] = None


class GenerateToolResponse(BaseModel):
    suggestion: dict


class CloneToolRequest(BaseModel):
    new_tool_id: str = Field(..., min_length=1, max_length=50)
    new_name: Optional[str] = None


class ExportFormat(BaseModel):
    format: str = Field(default="json", pattern="^(json|markdown)$")


@router.get("/tools")
async def list_admin_tools(
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
    domain: Optional[str] = Query(None),
):
    """列出当前用户可见的工具。"""
    stmt = select(AgentTool)
    if current_user.role != "admin":
        stmt = stmt.where(
            (AgentTool.owner_role.is_(None)) | (AgentTool.owner_role == current_user.role)
        )
    if domain:
        stmt = stmt.where(AgentTool.domain == domain)
    stmt = stmt.order_by(AgentTool.priority.asc(), AgentTool.name.asc())
    result = await db.execute(stmt)
    tools = result.scalars().all()
    return {"success": True, "data": [_tool_to_dict(t) for t in tools]}


@router.get("/tools/templates")
async def list_tool_templates(
    current_user: User = Depends(get_current_active_user),
):
    """列出所有内置工具模板。"""
    templates = get_builtin_templates()
    return {
        "success": True,
        "data": [
            {
                "template_id": t["template_id"],
                "name": t["name"],
                "description": t["description"],
                "category": t["category"],
                "icon": t.get("icon"),
                "color": t.get("color"),
            }
            for t in templates
        ],
    }


@router.get("/tools/templates/{template_id}")
async def get_tool_template_detail(
    template_id: str,
    current_user: User = Depends(get_current_active_user),
):
    """获取单个模板详情（包含完整 tool 配置）。"""
    template = get_template_by_id(template_id)
    if not template:
        raise HTTPException(status_code=404, detail="模板不存在")
    return {"success": True, "data": template}



@router.get("/tools/{tool_id}")
async def get_admin_tool_detail(
    tool_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """获取单个工具详情。"""
    tool = await get_tool(db, tool_id)
    if not tool:
        raise HTTPException(status_code=404, detail="工具不存在")
    if current_user.role != "admin" and tool.owner_role and tool.owner_role != current_user.role:
        raise HTTPException(status_code=403, detail="无权查看该工具")
    return {"success": True, "data": _tool_to_dict(tool)}


@router.post("/tools")
async def create_admin_tool(
    req: ToolCreateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """创建新工具（仅 admin）。"""
    data = req.model_dump()
    # 检查 tool_id 是否已存在
    existing = await get_tool(db, data["tool_id"])
    if existing:
        raise HTTPException(status_code=400, detail="tool_id 已存在")

    # 如果指定了 task_type 且开启自动创建路由，确保 model_route_configs 中存在该任务类型
    if req.task_type and req.auto_create_route:
        await _ensure_route_config(db, req.task_type)

    # auto_create_route 不是模型字段，需要移除
    data.pop("auto_create_route", None)

    tool = await create_or_update_tool(db, data)
    return {"success": True, "data": _tool_to_dict(tool)}


@router.put("/tools/{tool_id}")
async def update_admin_tool(
    tool_id: str,
    req: ToolUpdateRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """更新工具（仅 admin）。"""
    tool = await get_tool(db, tool_id)
    if not tool:
        raise HTTPException(status_code=404, detail="工具不存在")
    if tool.is_builtin:
        raise HTTPException(status_code=400, detail="内置工具不支持修改")

    update_data = {k: v for k, v in req.model_dump().items() if v is not None}
    for key, value in update_data.items():
        setattr(tool, key, value)

    # 如果更新时指定了新的 task_type，自动确保路由配置存在
    if req.task_type:
        await _ensure_route_config(db, req.task_type)

    tool.updated_at = datetime.utcnow()
    await db.commit()
    await db.refresh(tool)
    return {"success": True, "data": _tool_to_dict(tool)}


@router.delete("/tools/{tool_id}")
async def delete_admin_tool(
    tool_id: str,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """删除工具（仅 admin，且不能删除内置工具）。"""
    tool = await get_tool(db, tool_id)
    if not tool:
        raise HTTPException(status_code=404, detail="工具不存在")
    if tool.is_builtin:
        raise HTTPException(status_code=400, detail="内置工具不允许删除")

    await db.delete(tool)
    await db.commit()
    return {"success": True, "data": {"tool_id": tool_id}}


@router.post("/tools/match")
async def match_admin_tool_endpoint(
    req: MatchRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """测试工具匹配效果（关键词 + 语义描述）。"""
    from src.agent_tools.matcher import _keyword_score, _pattern_score

    query_lower = req.query.lower()
    tools = await match_tools(db, req.query, domain_hint=req.domain_hint, top_k=req.top_k)

    results = []
    for t in tools:
        keyword_score = _keyword_score(query_lower, t.trigger_keywords or "")
        pattern_score = _pattern_score(query_lower, t.trigger_patterns or [])
        desc_score = _semantic_description_score(query_lower, t.description, t.when_to_use)
        total_score = keyword_score + pattern_score + desc_score

        reasons = []
        if keyword_score > 0:
            reasons.append(f"关键词命中 ({keyword_score})")
        if pattern_score > 0:
            reasons.append(f"正则匹配 (+{pattern_score})")
        if desc_score > 0:
            reasons.append(f"语义描述匹配 (+{desc_score})")

        results.append(
            MatchResponse(
                tool_id=t.tool_id,
                name=t.name,
                description=t.description,
                priority=t.priority,
                score=total_score,
                match_reason="; ".join(reasons) or "未命中",
            ).model_dump()
        )

    # 按综合分数降序
    results.sort(key=lambda x: -x["score"])
    return {"success": True, "data": results}


def _semantic_description_score(query: str, description: str, when_to_use: Optional[str]) -> int:
    """基于描述和 when_to_use 的简单语义匹配分数。

    未来可替换为 embedding 相似度计算。
    """
    score = 0
    text = f"{description or ''} {when_to_use or ''}".lower()
    if not text.strip():
        return 0

    # 统计 query 中有效词在描述中的命中情况
    query_words = [w for w in re.findall(r"[\u4e00-\u9fa5a-z0-9]+", query) if len(w) >= 2]
    matched = 0
    for word in query_words:
        if word in text:
            matched += 1
            score += len(word)

    # 如果描述中命中了超过一半的查询词，给予额外加分
    if query_words and matched / len(query_words) >= 0.5:
        score += 3
    return min(score, 10)  # 封顶避免喧宾夺主


@router.post("/tools/{tool_id}/test")
async def test_admin_tool(
    tool_id: str,
    params: dict,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """测试单个工具执行（仅 admin）。"""
    tool = await get_tool(db, tool_id)
    if not tool:
        raise HTTPException(status_code=404, detail="工具不存在")

    result = await execute_tool(tool, params)
    return {"success": True, "data": result}


@router.post("/tools/generate")
async def generate_tool_from_description(
    req: GenerateToolRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """根据自然语言描述生成工具配置建议（NL2Tool）。"""
    suggestion = await _generate_tool_suggestion(db, req.description, req.domain_hint)
    return {"success": True, "data": suggestion}


@router.post("/tools/{tool_id}/clone")
async def clone_admin_tool(
    tool_id: str,
    req: CloneToolRequest,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """克隆一个现有工具（内置工具也可克隆）。"""
    source = await get_tool(db, tool_id)
    if not source:
        raise HTTPException(status_code=404, detail="原工具不存在")

    existing = await get_tool(db, req.new_tool_id)
    if existing:
        raise HTTPException(status_code=400, detail="新工具编码已存在")

    clone_data = _tool_to_dict(source)
    clone_data.pop("id", None)
    clone_data["tool_id"] = req.new_tool_id
    clone_data["name"] = req.new_name or f"{source.name} (副本)"
    clone_data["is_builtin"] = False
    clone_data["status"] = "active"
    clone_data["usage_count"] = 0
    clone_data["last_used_at"] = None
    clone_data["created_at"] = datetime.utcnow()
    clone_data["updated_at"] = datetime.utcnow()

    # 确保路由配置存在
    if clone_data.get("task_type"):
        await _ensure_route_config(db, clone_data["task_type"])

    new_tool = await create_or_update_tool(db, clone_data)
    return {"success": True, "data": _tool_to_dict(new_tool)}


@router.post("/tools/import")
async def import_admin_tool(
    data: dict,
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(require_admin),
):
    """从 JSON/Markdown 导入工具。"""
    imported = await _import_tool_data(db, data)
    return {"success": True, "data": _tool_to_dict(imported)}


@router.get("/tools/{tool_id}/export")
async def export_admin_tool(
    tool_id: str,
    format: str = Query("json", pattern="^(json|markdown)$"),
    db: AsyncSession = Depends(get_db),
    current_user: User = Depends(get_current_active_user),
):
    """导出工具配置为 JSON 或 Markdown（Skill 格式）。"""
    tool = await get_tool(db, tool_id)
    if not tool:
        raise HTTPException(status_code=404, detail="工具不存在")

    if format == "markdown":
        content = _tool_to_markdown(tool)
    else:
        content = json.dumps(_tool_to_dict(tool), ensure_ascii=False, indent=2)

    return {
        "success": True,
        "data": {
            "tool_id": tool.tool_id,
            "format": format,
            "content": content,
        },
    }


async def _generate_tool_suggestion(
    db: AsyncSession,
    user_description: str,
    domain_hint: Optional[str] = None,
) -> dict:
    """调用 LLM 根据用户描述生成工具配置草稿。"""
    router = ModelRouter(db)
    try:
        model = await router.get_chat_model("chat", streaming=False)
    except Exception:
        model = await get_chat_model_for_task("chat")

    if not model:
        raise HTTPException(status_code=503, detail="无可用对话模型，无法生成工具建议")

    # 读取现有任务类型，优先复用
    from src.db.models import ModelRouteConfig
    result = await db.execute(select(ModelRouteConfig.task_type))
    existing_task_types = [row[0] for row in result.all() if row[0]]

    system_prompt = f"""你是一名 SoLa Agent 工具设计专家。请根据用户的自然语言描述，生成一份工具配置 JSON。

现有任务类型（优先复用）：{', '.join(existing_task_types) or '无'}

请严格返回以下 JSON 格式，不要包含其他解释：
{{
  "tool_id": "snake_case 唯一编码",
  "name": "工具中文名",
  "domain": "领域，如 法务/人力资源/办公效率/文档处理",
  "sub_domain": "细分领域",
  "tags": ["标签1", "标签2"],
  "trigger_keywords": "逗号分隔的关键词",
  "description": "给模型看的工具功能说明（1-2句话）",
  "when_to_use": "何时应该调用此工具（1-2句话）",
  "examples": [{{"query": "示例用户问题", "params": {{"key": "value"}}}}],
  "variables": [{{"name": "参数名", "type": "string", "description": "参数说明", "required": true}}],
  "instructions": "Prompt 型工具的完整执行指令",
  "implementation_type": "prompt",
  "task_type": "从现有任务类型中选择最合适的，或建议一个新的",
  "parameters": {{"type": "object", "properties": {{...}}, "required": [...]}},
  "response_schema": {{"type": "object", "properties": {{...}}}},
  "priority": 10,
  "version": "1.0.0"
}}

注意：
- 如果涉及文件处理，参数中应包含 file_path。
- JSON Schema 必须合法。
- task_type 优先复用现有类型，不要随意新建。

instructions 编写原则（务必遵守）：
1. 精炼优先：模型已经很聪明，只写它不知道的领域流程、规则与输出格式；每句话都要值得它的 token 成本；优先用具体示例代替冗长解释。
2. 自由度匹配任务脆弱度：多种做法都合理时用文字指引（高自由度）；有优选模式但允许变化时用分步/伪代码（中自由度）；操作易错、结果必须一致时给出明确步骤和固定输出格式（低自由度）。
3. description 与 when_to_use 决定工具何时被触发，必须清楚、全面地说明工具是什么、什么场景该用；trigger_keywords 覆盖用户的常见说法（含口语）。
4. instructions 控制在约 200 行以内，只保留核心流程与格式要求。"""

    messages = [
        SystemMessage(content=system_prompt),
        HumanMessage(content=f"用户需求：{user_description}\n\n领域提示：{domain_hint or '无'}"),
    ]

    try:
        response = await model.ainvoke(messages)
        content = str(response.content)
        # 尝试提取 JSON 代码块
        json_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", content, re.DOTALL)
        if json_match:
            content = json_match.group(1)
        suggestion = json.loads(content)
    except json.JSONDecodeError as e:
        raise HTTPException(status_code=500, detail=f"模型输出解析失败: {e}")
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"工具生成失败: {e}")

    # 兜底填充
    suggestion.setdefault("implementation_type", "prompt")
    suggestion.setdefault("status", "active")
    suggestion.setdefault("priority", 10)
    suggestion.setdefault("version", "1.0.0")
    suggestion.setdefault("auto_create_route", True)
    return suggestion


async def _import_tool_data(db: AsyncSession, data: dict) -> AgentTool:
    """解析导入数据并创建工具。支持纯 tool 对象或带 template 包装的对象。"""
    if "tool" in data:
        tool_data = data["tool"]
    elif "tool_id" in data:
        tool_data = data
    else:
        raise HTTPException(status_code=400, detail="导入数据缺少 tool_id 或 tool 字段")

    # Markdown 格式会在前端转换，后端只处理 JSON
    tool_data.pop("id", None)
    tool_data.pop("is_builtin", None)
    tool_data["is_builtin"] = False
    tool_data["usage_count"] = 0
    tool_data["last_used_at"] = None

    tool_id = tool_data.get("tool_id")
    if not tool_id:
        raise HTTPException(status_code=400, detail="tool_id 不能为空")

    existing = await get_tool(db, tool_id)
    if existing:
        raise HTTPException(status_code=400, detail=f"tool_id {tool_id} 已存在")

    if tool_data.get("task_type"):
        await _ensure_route_config(db, tool_data["task_type"])

    return await create_or_update_tool(db, tool_data)


def _tool_to_markdown(tool: AgentTool) -> str:
    """将工具导出为 Skill Markdown 格式。"""
    lines = [
        "---",
        f"tool_id: {tool.tool_id}",
        f"name: {tool.name}",
        f"domain: {tool.domain or ''}",
        f"sub_domain: {tool.sub_domain or ''}",
        f"implementation_type: {tool.implementation_type}",
        f"task_type: {tool.task_type or ''}",
        f"model_override: {tool.model_override or ''}",
        f"status: {tool.status}",
        f"priority: {tool.priority}",
        f"version: {tool.version}",
        "---",
        "",
        f"# {tool.name}",
        "",
        f"**描述**：{tool.description}",
        "",
        f"**何时使用**：{tool.when_to_use or ''}",
        "",
        "## 指令",
        "",
        tool.instructions or "",
        "",
        "## 参数",
        "",
        "```json",
        json.dumps(tool.parameters or {}, ensure_ascii=False, indent=2),
        "```",
        "",
        "## 输出格式",
        "",
        "```json",
        json.dumps(tool.response_schema or {}, ensure_ascii=False, indent=2),
        "```",
    ]
    return "\n".join(lines)


async def _ensure_route_config(db: AsyncSession, task_type: str) -> None:
    """如果 task_type 在 model_route_configs 中不存在，则创建一条空记录。"""
    from src.db.models import ModelRouteConfig

    result = await db.execute(
        select(ModelRouteConfig).where(ModelRouteConfig.task_type == task_type)
    )
    config = result.scalar_one_or_none()
    if not config:
        config = ModelRouteConfig(
            task_type=task_type,
            primary_model="",
            fallback_model=None,
            temperature=0.7,
        )
        db.add(config)
        await db.commit()


def _tool_to_dict(tool: AgentTool) -> dict:
    return {
        "id": tool.id,
        "tool_id": tool.tool_id,
        "name": tool.name,
        "domain": tool.domain,
        "sub_domain": tool.sub_domain,
        "tags": tool.tags,
        "trigger_keywords": tool.trigger_keywords,
        "trigger_patterns": tool.trigger_patterns,
        "description": tool.description,
        "when_to_use": tool.when_to_use,
        "examples": tool.examples,
        "variables": tool.variables,
        "instructions": tool.instructions,
        "implementation_type": tool.implementation_type,
        "model_override": tool.model_override,
        "task_type": tool.task_type,
        "scope": getattr(tool, "scope", "general") or "general",
        "bound_ontology": getattr(tool, "bound_ontology", None),
        "parameters": tool.parameters,
        "response_schema": tool.response_schema,
        "runtime_config": tool.runtime_config,
        "is_builtin": tool.is_builtin,
        "is_clonable": tool.is_clonable,
        "status": tool.status,
        "priority": tool.priority,
        "version": tool.version,
        "owner_role": tool.owner_role,
        "icon": tool.icon,
        "color": tool.color,
        "usage_count": tool.usage_count,
        "last_used_at": tool.last_used_at.isoformat() if tool.last_used_at else None,
        "created_at": tool.created_at.isoformat() if tool.created_at else None,
        "updated_at": tool.updated_at.isoformat() if tool.updated_at else None,
    }
