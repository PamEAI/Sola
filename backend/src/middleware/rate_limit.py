"""Simple in-memory rate limiting middleware.

This is intentionally lightweight (no Redis dependency) so it works in both
Docker and future single-executable deployments. For multi-instance deployments
behind a load balancer, replace with a Redis-backed limiter.
"""

import time
import logging
from collections import defaultdict
from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

logger = logging.getLogger(__name__)


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Rate limit by client IP for sensitive endpoints.

    Defaults:
    - auth endpoints: 10 requests / minute
    - model test endpoint: 10 requests / minute
    """

    def __init__(self, app, auth_limit: int = 10, auth_window: int = 60, test_limit: int = 10, test_window: int = 60):
        super().__init__(app)
        self.auth_limit = auth_limit
        self.auth_window = auth_window
        self.test_limit = test_limit
        self.test_window = test_window
        self._requests: dict[str, list[float]] = defaultdict(list)

    def _client_ip(self, request: Request) -> str:
        forwarded = request.headers.get("X-Forwarded-For")
        if forwarded:
            return forwarded.split(",")[0].strip()
        return request.client.host if request.client else "unknown"

    def _is_limited(self, key: str, limit: int, window: int) -> bool:
        now = time.time()
        window_start = now - window
        timestamps = self._requests[key]
        # keep only requests inside the current window
        timestamps[:] = [t for t in timestamps if t > window_start]
        if len(timestamps) >= limit:
            return True
        timestamps.append(now)
        return False

    async def dispatch(self, request: Request, call_next):
        path = request.url.path
        ip = self._client_ip(request)

        if path.startswith("/api/v2/auth/"):
            key = f"auth:{ip}"
            if self._is_limited(key, self.auth_limit, self.auth_window):
                logger.warning(f"Rate limit hit for {path} from {ip}")
                return JSONResponse(
                    status_code=429,
                    content={"success": False, "error": {"message": "请求过于频繁，请稍后再试", "code": 429}},
                )

        if path in ("/api/v2/models/available/test", "/api/v2/models/available/test/"):
            key = f"model_test:{ip}"
            if self._is_limited(key, self.test_limit, self.test_window):
                logger.warning(f"Rate limit hit for {path} from {ip}")
                return JSONResponse(
                    status_code=429,
                    content={"success": False, "error": {"message": "请求过于频繁，请稍后再试", "code": 429}},
                )

        return await call_next(request)
