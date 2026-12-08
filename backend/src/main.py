import asyncio
import json
import logging
from contextlib import asynccontextmanager
from datetime import datetime

# Fix for psycopg on Windows
if asyncio.get_event_loop_policy().__class__.__name__ == "WindowsProactorEventLoopPolicy":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

import socketio
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from psycopg_pool import AsyncConnectionPool

from src.config import settings
from src.db.engine import init_db, async_session_maker
from src.tasks.cleanup import run_cleanup_scheduler
from src.agent_tools.builtins import BUILTIN_TOOLS
from src.agent_tools.registry import create_or_update_tool
from src.ontology.storage import ensure_builtin_ontology
from src.api import health, agent, agent_sessions, documents, tasks, models as models_api, system, auth, users, admin, agent_tools as agent_tools_api, mcp, ontologies, exports, workspace
from src.middleware.security import SecurityHeadersMiddleware
from src.middleware.rate_limit import RateLimitMiddleware

logger = logging.getLogger(__name__)

# Ensure application logs are visible when running under uvicorn (which may set
# root logger level to WARNING). We attach a dedicated handler to the "src"
# namespace so startup/teardown messages are not silently dropped.
_src_logger = logging.getLogger("src")
_src_logger.setLevel(logging.INFO)
if not _src_logger.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(
        logging.Formatter("%(asctime)s - %(name)s - %(levelname)s - %(message)s")
    )
    _src_logger.addHandler(_handler)


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Uvicorn resets logging during startup; re-attach a handler here so our
    # application logs are actually emitted from the lifespan onward.
    app_logger = logging.getLogger("src")
    app_logger.setLevel(logging.INFO)
    if not app_logger.handlers:
        handler = logging.StreamHandler()
        handler.setFormatter(
            logging.Formatter("%(asctime)s - %(name)s - %(levelname)s - %(message)s")
        )
        app_logger.addHandler(handler)

    # Startup
    await init_db()

    # Ensure storage directories exist so tool outputs / uploads / temp files
    # always land inside the whitelisted roots (exports_dir / agent_uploads_dir).
    from pathlib import Path as _Path
    for _d in (
        settings.uploads_dir,
        settings.agent_uploads_dir,
        settings.exports_dir,
        settings.parse_results_dir,
        settings.temp_dir,
        settings.workspace_dir,
        settings.context_dir,  # 大工具结果落盘目录（上下文管理第一阶段）
    ):
        try:
            _Path(_d).mkdir(parents=True, exist_ok=True)
        except OSError as _e:
            logger.warning(f"无法创建数据目录 {_d}: {_e}")

    # Security: warn if the default/weak secret key is still in use
    if settings.secret_key in ("dev-secret-key-change-in-production", "your-secret-key", "secret", "changeme"):
        logger.critical(
            "SECURITY WARNING: default SECRET_KEY is being used. "
            "Set a strong random SECRET_KEY via environment variable before deploying to production."
        )

    # Initialize LangGraph checkpointer pool once at startup in the same event loop
    # that will handle requests. This avoids "couldn't get a connection after 30 sec"
    # caused by opening the pool in a different event loop context.
    app.state.checkpointer = None
    app.state.checkpointer_pool = None
    try:
        conninfo = settings.database_url.replace("+asyncpg", "")
        pool = AsyncConnectionPool(
            conninfo=conninfo,
            min_size=0,
            max_size=20,
            open=False,
        )
        await pool.open(wait=True, timeout=10)
        saver = AsyncPostgresSaver(pool)
        for i, migration in enumerate(saver.MIGRATIONS):
            saver.MIGRATIONS[i] = migration.replace("CREATE INDEX CONCURRENTLY", "CREATE INDEX")
        await saver.setup()
        app.state.checkpointer = saver
        app.state.checkpointer_pool = pool
        logger.info("Agent checkpointer pool initialized")
    except Exception as e:
        logger.exception(f"Failed to initialize agent checkpointer: {e}")

    # Register built-in agent tools into the tool registry
    try:
        async with async_session_maker() as db:
            for tool_data in BUILTIN_TOOLS:
                await create_or_update_tool(db, tool_data)
        logger.info(f"Registered {len(BUILTIN_TOOLS)} built-in agent tools")
    except Exception as e:
        logger.exception(f"Failed to register built-in agent tools: {e}")

    # Ensure built-in ontologies are available
    try:
        async with async_session_maker() as db:
            import os
            base_dir = os.path.join(os.path.dirname(__file__), "ontology", "data")
            await ensure_builtin_ontology(
                db,
                name="contract-review",
                namespace="http://sola.local/ontology/contract-review",
                source_file=os.path.join(base_dir, "contract_review.ttl"),
                description="合同审查业务本体（PoC）",
            )
            await ensure_builtin_ontology(
                db,
                name="procurement-review",
                namespace="http://sola.local/ontology/procurement-review",
                source_file=os.path.join(base_dir, "procurement_review.ttl"),
                description="采购审查业务本体",
            )
            await ensure_builtin_ontology(
                db,
                name="doc-pipeline",
                namespace="http://sola.local/ontology/doc-pipeline",
                source_file=os.path.join(base_dir, "doc_pipeline.ttl"),
                description="文档批量处理流水线剧本（可选：解压→分拣→批量解析→批量提取→汇总）",
            )
        logger.info("Built-in ontologies ensured")
    except Exception as e:
        logger.exception(f"Failed to ensure built-in ontologies: {e}")

    # Start background cleanup scheduler for old agent chat attachments
    cleanup_task = asyncio.create_task(run_cleanup_scheduler())

    yield

    # Shutdown
    cleanup_task.cancel()
    try:
        await cleanup_task
    except asyncio.CancelledError:
        pass

    if app.state.checkpointer_pool is not None:
        try:
            await app.state.checkpointer_pool.close()
            logger.info("Agent checkpointer pool closed")
        except Exception:
            pass


# FastAPI app
app = FastAPI(
    title="SoLa Backend",
    version="3.1.0",
    lifespan=lifespan,
)

# CORS: default to localhost frontend; set CORS_ORIGIN env for custom origins.
# Supports comma-separated origins, e.g. "http://192.168.1.100:6577,http://sola.example.com"
_default_origins = [
    "http://localhost:6577",
    "http://127.0.0.1:6577",
    "http://localhost",
    "http://127.0.0.1",
]
if settings.cors_origin == "*":
    _cors_origins = ["*"]
elif settings.cors_origin:
    _cors_origins = [o.strip() for o in settings.cors_origin.split(",") if o.strip()]
else:
    _cors_origins = _default_origins
app.add_middleware(
    CORSMiddleware,
    allow_origins=_cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Security headers and rate limiting
app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(RateLimitMiddleware)


# Response envelope middleware
@app.middleware("http")
async def envelope_middleware(request, call_next):
    response = await call_next(request)
    # Only envelope JSON responses from our API routes
    if (
        request.url.path.startswith("/api/")
        and response.status_code < 400
        and response.headers.get("content-type", "").startswith("application/json")
    ):
        body = b""
        async for chunk in response.body_iterator:
            body += chunk
        try:
            data = json.loads(body)
            if isinstance(data, dict) and "success" not in data:
                body = json.dumps({"success": True, "data": data, "timestamp": datetime.utcnow().isoformat()}).encode()
                response.headers["content-length"] = str(len(body))
                return JSONResponse(content=json.loads(body), status_code=response.status_code, headers=dict(response.headers))
        except Exception:
            pass
        return JSONResponse(content=json.loads(body) if body else {}, status_code=response.status_code, headers=dict(response.headers))
    return response


# Middleware
from src.middleware.audit import AuditMiddleware
app.add_middleware(AuditMiddleware)

# Exception handlers
from fastapi import HTTPException
from fastapi.responses import JSONResponse

@app.exception_handler(HTTPException)
async def http_exception_handler(request, exc: HTTPException):
    """统一 HTTPException 响应格式。"""
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "success": False,
            "error": {"message": exc.detail, "code": exc.status_code},
            "timestamp": datetime.utcnow().isoformat(),
        },
    )


@app.exception_handler(Exception)
async def general_exception_handler(request, exc: Exception):
    """统一通用异常响应格式。"""
    return JSONResponse(
        status_code=500,
        content={
            "success": False,
            "error": {"message": str(exc), "code": 500},
            "timestamp": datetime.utcnow().isoformat(),
        },
    )


# Routes
app.include_router(health.router, prefix="/health", tags=["health"])
app.include_router(auth.router, prefix="/api/v2/auth", tags=["auth"])
app.include_router(users.router, prefix="/api/v2/users", tags=["users"])

app.include_router(agent.router, prefix="/api/v2/agent", tags=["agent"])
app.include_router(agent_tools_api.router, prefix="/api/v2/admin", tags=["admin-tools"])
app.include_router(mcp.router, prefix="/api/v2/admin", tags=["mcp"])
app.include_router(ontologies.router, prefix="/api/v2/admin", tags=["ontologies"])
app.include_router(agent_sessions.router, prefix="/api/v2/agent/sessions", tags=["agent-sessions"])
app.include_router(documents.router, prefix="/api/v2/documents", tags=["documents"])
app.include_router(tasks.router, prefix="/api/v2/tasks", tags=["tasks"])
app.include_router(models_api.router, prefix="/api/v2/models", tags=["models"])
app.include_router(system.router, prefix="/api/v2/system", tags=["system"])
app.include_router(admin.router, prefix="/api/v2/admin", tags=["admin"])
app.include_router(exports.router, prefix="/api/v2", tags=["exports"])
app.include_router(workspace.router, prefix="/api/v2/agent/workspace", tags=["workspace"])


# Prometheus metrics endpoint (exposes ontology counters + default process metrics)
@app.get("/metrics", tags=["monitoring"])
async def prometheus_metrics():
    from fastapi.responses import Response
    from src.ontology.metrics import get_metrics

    content, content_type = get_metrics().prometheus_format()
    return Response(content=content, media_type=content_type)


# Socket.IO: align CORS with HTTP CORS origins
sio = socketio.AsyncServer(async_mode="asgi", cors_allowed_origins=_cors_origins)
asgi_app = socketio.ASGIApp(sio, other_asgi_app=app)


@sio.event
async def connect(sid, environ):
    print(f"Client connected: {sid}")


@sio.event
async def disconnect(sid):
    print(f"Client disconnected: {sid}")


@sio.on("subscribe:task")
async def subscribe_task(sid, data):
    task_id = data.get("taskId")
    if task_id:
        room = f"task:{task_id}"
        await sio.enter_room(sid, room)
        print(f"{sid} subscribed to {room}")


@sio.on("unsubscribe:task")
async def unsubscribe_task(sid, data):
    task_id = data.get("taskId")
    if task_id:
        room = f"task:{task_id}"
        await sio.leave_room(sid, room)


@sio.on("worker:emit")
async def worker_emit(sid, data):
    """Worker 进程通过客户端连接转发事件到指定房间。"""
    event = data.get("event")
    room = data.get("room")
    payload = data.get("payload")
    if event and room and payload is not None:
        await sio.emit(event, payload, room=room)


# Helpers for workers to emit progress
async def emit_task_progress(task_id: str, progress: int, stage: str, message: str = ""):
    room = f"task:{task_id}"
    await sio.emit("task:progress", {"taskId": task_id, "progress": progress, "stage": stage, "message": message}, room=room)


async def emit_task_complete(task_id: str, status: str, result: dict = None):
    room = f"task:{task_id}"
    await sio.emit("task:complete", {"taskId": task_id, "status": status, "result": result}, room=room)


async def emit_task_failed(task_id: str, error: str):
    room = f"task:{task_id}"
    await sio.emit("task:failed", {"taskId": task_id, "error": error}, room=room)
