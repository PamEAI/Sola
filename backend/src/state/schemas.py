from typing import Annotated, Sequence, TypedDict, Optional, Any
from langchain_core.messages import AnyMessage
from langgraph.graph import add_messages


class AgentState(TypedDict):
    """主 Agent 图的状态"""
    messages: Annotated[Sequence[AnyMessage], add_messages]
    uploaded_docs: list[dict]
    summary: Optional[str]


class ParseState(TypedDict):
    """文档解析子图的状态"""
    document_id: str
    file_path: str
    file_type: str
    content: str
    method: str
    error: Optional[str]
    model_used: Optional[str]


class ExtractState(TypedDict):
    """信息提取子图的状态"""
    document_id: str
    template_id: str
    parsed_content: str
    fields: dict
    overall_confidence: float
    error: Optional[str]
    model_used: Optional[str]


class ConvertState(TypedDict):
    """格式转换子图的状态"""
    document_ids: list[str]
    format: str
    template_id: Optional[str]
    output_path: Optional[str]
    error: Optional[str]
