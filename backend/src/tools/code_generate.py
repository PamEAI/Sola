from langchain_core.tools import tool


@tool
def code_generate(task: str, language: str = "python", context: str = "") -> dict:
    """生成、解释、重构代码。此工具仅记录请求，实际代码生成由 LLM 在对话中完成。"""
    return {
        "task": task,
        "language": language,
        "context": context,
        "method": "code_generate",
    }
