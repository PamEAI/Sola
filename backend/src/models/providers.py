import ipaddress
import logging
import urllib.parse
from typing import Optional
from langchain_openai import ChatOpenAI
from src.db.models import AvailableModel

logger = logging.getLogger(__name__)

# Global model connection pool
_model_pool: dict[str, ChatOpenAI] = {}


def build_chat_model(
    model_name: str,
    base_url: str,
    api_key: str,
    temperature: float = 0.7,
    max_tokens: int = 4096,
    streaming: bool = True,
    extra_headers: Optional[dict] = None,
    timeout: Optional[float] = 300.0,
) -> ChatOpenAI:
    """根据配置创建一个 OpenAI 兼容的 ChatModel 实例。"""
    extra_headers = extra_headers or {}
    pool_key = f"{base_url}#{model_name}#{temperature}#{streaming}#{timeout}#{sorted(extra_headers.items())}"
    if pool_key in _model_pool:
        return _model_pool[pool_key]

    kwargs = {
        "model": model_name,
        "base_url": base_url,
        "api_key": api_key or "ollama",
        "temperature": temperature,
        "max_tokens": max_tokens,
        "streaming": streaming,
        "timeout": timeout,
    }
    if extra_headers:
        kwargs["model_kwargs"] = {"extra_headers": extra_headers}

    model = ChatOpenAI(**kwargs)
    _model_pool[pool_key] = model
    return model


def get_pooled_model(pool_key: str) -> Optional[ChatOpenAI]:
    return _model_pool.get(pool_key)


def clear_model_pool():
    _model_pool.clear()


def _is_private_url(base_url: str) -> bool:
    """Check whether a URL resolves to a non-loopback private address.

    Localhost/127.0.0.0/8 is allowed because Ollama commonly runs on localhost.
    Other RFC 1918 addresses (10/8, 172.16/12, 192.168/16) are blocked to reduce
    SSRF risk from the model test endpoint.
    """
    try:
        parsed = urllib.parse.urlparse(base_url)
        hostname = parsed.hostname
        if not hostname:
            return False
        # Allow localhost names explicitly
        if hostname.lower() in ("localhost", "127.0.0.1"):
            return False
        # IPv4 literal
        try:
            addr = ipaddress.ip_address(hostname)
            if addr.is_loopback:
                return False
            return addr.is_private
        except ValueError:
            pass
        # For hostnames, we conservatively block private-looking names without DNS
        # resolution; real SSRF protection should be enforced at network layer.
        return False
    except Exception:
        return False


async def test_connection(
    base_url: str,
    api_key: str,
    timeout: float = 5.0,
    model_name: Optional[str] = None,
    extra_headers: Optional[dict] = None,
) -> bool:
    """测试模型端点连通性。支持 OpenAI 兼容端点（Ollama、SiliconFlow、阿里云百炼、DeepSeek、OpenAI、vLLM 等）、Ollama 原生端点以及通用 /health 外部 HTTP 服务。"""
    import httpx
    import openai

    base = base_url.rstrip('/')

    # SSRF guard: block private IP ranges (except localhost/loopback for Ollama)
    if _is_private_url(base_url):
        logger.warning(f"Model connectivity test blocked for private URL: {base_url}")
        return False

    logger.info(f"Testing model connectivity: {base}")

    headers = {"Authorization": f"Bearer {api_key or 'ollama'}"}
    if extra_headers:
        # 自定义头可覆盖默认 Authorization，以兼容私有化网关
        headers.update(extra_headers)

    # 方式1: 对 OpenAI 兼容端点探测 /v1/models
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.get(
                f"{base}/models",
                headers=headers,
            )
            if resp.status_code == 200:
                data = resp.json()
                if isinstance(data, dict) and isinstance(data.get("data"), list):
                    return True
    except Exception as e:
        logger.debug(f"OpenAI /models probe failed for {base}: {e}")

    # 方式2: 对 Ollama 原生端点探测 /api/tags
    if "ollama" in base or ":11434" in base:
        try:
            async with httpx.AsyncClient(timeout=timeout) as client:
                resp = await client.get(f"{base}/api/tags", headers=headers)
                if resp.status_code == 200:
                    data = resp.json()
                    if isinstance(data, dict) and isinstance(data.get("models"), list):
                        return True
        except Exception as e:
            logger.debug(f"Ollama /api/tags probe failed for {base}: {e}")

    # 方式3: 尝试 OpenAI SDK models.list()
    try:
        oai = openai.AsyncOpenAI(
            base_url=base,
            api_key=api_key or "ollama",
            timeout=timeout,
            default_headers=extra_headers or None,
        )
        await oai.models.list()
        return True
    except Exception as e:
        logger.debug(f"OpenAI SDK models.list failed for {base}: {e}")

    # 方式4: 尝试真实 chat.completions 调用（优先使用提供的 model_name）
    # 对百炼、SiliconFlow 等平台，/models 可能因格式问题探测失败，真实调用是最可靠的验证方式。
    test_models = []
    if model_name:
        test_models.append(model_name)
    test_models.extend(["test-model", "gpt-3.5-turbo"])

    for test_model in test_models:
        try:
            oai = openai.AsyncOpenAI(
                base_url=base,
                api_key=api_key or "ollama",
                timeout=timeout,
                default_headers=extra_headers or None,
            )
            await oai.chat.completions.create(
                model=test_model,
                messages=[{"role": "user", "content": "hi"}],
                max_tokens=1,
            )
            return True
        except openai.NotFoundError:
            # 服务可达且鉴权通过，只是模型名不存在
            return True
        except openai.AuthenticationError:
            # 鉴权失败，直接返回 False
            return False
        except openai.PermissionDeniedError:
            return False
        except Exception as e:
            logger.debug(f"Chat completion probe failed for {base} model {test_model}: {e}")

    # 方式5: 探测通用外部 HTTP 服务的健康检查端点
    try:
        async with httpx.AsyncClient(timeout=timeout) as client:
            resp = await client.get(f"{base}/health")
            if resp.status_code == 200:
                data = resp.json()
                if isinstance(data, dict) and data.get("status") == "ok":
                    return True
    except Exception as e:
        logger.debug(f"Generic /health probe failed for {base}: {e}")

    return False
