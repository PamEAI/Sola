import time
from datetime import datetime
from fastapi import Request
from starlette.middleware.base import BaseHTTPMiddleware
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import sessionmaker

from src.db.engine import engine
from src.db.models import OperationLog


class AuditMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        start_time = time.time()
        response = await call_next(request)
        duration_ms = int((time.time() - start_time) * 1000)

        # Skip health checks and static files
        if request.url.path in ['/health', '/docs', '/openapi.json', '/redoc']:
            return response
        if request.url.path.startswith('/static'):
            return response

        # Extract user info from request state (set by auth dependency)
        user_id = getattr(request.state, 'user_id', None)

        # Fire-and-forget logging (don't block response)
        try:
            AsyncSessionLocal = sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
            async with AsyncSessionLocal() as db:
                log = OperationLog(
                    user_id=user_id,
                    action=f"{request.method} {request.url.path}",
                    target_type="api",
                    details={
                        "method": request.method,
                        "path": str(request.url.path),
                        "status_code": response.status_code,
                        "duration_ms": duration_ms,
                    },
                )
                db.add(log)
                await db.commit()
        except Exception:
            pass

        return response
