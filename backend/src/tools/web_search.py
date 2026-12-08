"""网页搜索工具。

支持 Tavily Search API 与 SearXNG 自建实例，通过 httpx 直接调用。
默认使用 Tavily（https://tavily.com），返回已清洗的搜索结果摘要。
"""

import logging
from typing import Any

import httpx
from langchain_core.tools import tool

from src.config import settings

DEFAULT_TIMEOUT = 30


@tool
async def web_search(query: str, max_results: int = 5) -> dict[str, Any]:
    """执行网页搜索并返回结果列表。

    Args:
        query: 搜索关键词。
        max_results: 返回结果数量上限，默认 5。

    Returns:
        {"results": [{"title", "url", "content", "score"}]}
    """
    provider = settings.web_search_provider.lower()
    if provider == "searxng":
        return await _searxng_search(query, max_results)
    return await _tavily_search(query, max_results)


async def _tavily_search(query: str, max_results: int) -> dict[str, Any]:
    api_key = settings.web_search_api_key
    if not api_key:
        return {
            "error": "未配置网页搜索 API Key。请在后端 .env 中设置 WEB_SEARCH_API_KEY（Tavily API Key）。"
        }

    url = "https://api.tavily.com/search"
    payload = {
        "api_key": api_key,
        "query": query,
        "max_results": min(max(1, max_results), 20),
        "include_answer": False,
        "include_raw_content": False,
    }

    try:
        async with httpx.AsyncClient(timeout=DEFAULT_TIMEOUT) as client:
            response = await client.post(url, json=payload)
            response.raise_for_status()
            data = response.json()
    except httpx.HTTPStatusError as e:
        logging.warning(f"Tavily search failed: {e.response.status_code} {e.response.text}")
        return {"error": f"搜索服务返回错误: {e.response.status_code}"}
    except Exception as e:
        logging.warning(f"Tavily search failed: {e}")
        return {"error": f"搜索请求失败: {str(e)}"}

    results = []
    for item in data.get("results", []):
        results.append(
            {
                "title": item.get("title", ""),
                "url": item.get("url", ""),
                "content": item.get("content", ""),
                "score": item.get("score", 0.0),
            }
        )

    if not results:
        unresponsive = data.get("unresponsive_engines", [])
        hint = ""
        if unresponsive:
            hint = f"（引擎状态: {', '.join(f'{e}:{r}' for e, r in unresponsive)}）"
        return {"results": [], "message": f"未找到相关结果{hint}"}

    return {"results": results}


async def _searxng_search(query: str, max_results: int) -> dict[str, Any]:
    base_url = settings.web_search_api_base
    if not base_url:
        return {
            "error": "未配置 SearXNG API 地址。请在后端 .env 中设置 WEB_SEARCH_API_BASE。"
        }

    # 限制结果数，防止 LLM 滥用搜索
    max_results = max(1, min(max_results, 20))

    url = f"{base_url.rstrip('/')}/search"
    # 不指定 engines：由 SearXNG 使用配置中的全部可用引擎（bing/baidu/sogou 等）并发搜索，
    # 单个引擎被封/失败/超时时自动跳过（SearXNG 原生 unresponsive_engines 机制），
    # 实现动态引擎切换——某引擎被验证码封禁时其余引擎正常出结果。
    # 曾硬编码 engines=sogou,bing_news，导致搜狗被封（CAPTCHA）时普通搜索必然空结果。
    params: dict[str, Any] = {
        "q": query,
        "format": "json",
        "pageno": 1,
    }

    try:
        async with httpx.AsyncClient(timeout=DEFAULT_TIMEOUT) as client:
            response = await client.get(url, params=params)
            response.raise_for_status()
            data = response.json()
    except httpx.HTTPStatusError as e:
        logging.warning(f"SearXNG search failed: {e.response.status_code} {e.response.text}")
        return {"error": f"搜索服务返回错误: {e.response.status_code}"}
    except Exception as e:
        logging.warning(f"SearXNG search failed: {e}")
        return {"error": f"搜索请求失败: {str(e)}"}

    results = []
    for item in data.get("results", [])[:max_results]:
        results.append(
            {
                "title": item.get("title", ""),
                "url": item.get("url", ""),
                "content": item.get("content", ""),
                "score": 0.0,
            }
        )

    if not results:
        unresponsive = data.get("unresponsive_engines", [])
        hint = ""
        if unresponsive:
            engines_status = ", ".join(f"{e}:{r}" for e, r in unresponsive)
            hint = f"（引擎状态: {engines_status}）"
        return {"results": [], "message": f"未找到相关结果{hint}"}

    return {"results": results}
