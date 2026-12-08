from typing import Optional
from langgraph.checkpoint.postgres.aio import AsyncPostgresSaver
from src.config import settings

_checkpointer: Optional[AsyncPostgresSaver] = None


async def get_checkpointer() -> AsyncPostgresSaver:
    global _checkpointer
    if _checkpointer is None:
        from sqlalchemy.ext.asyncio import create_async_engine
        # Use the same DB but create a sync connection for PostgresSaver
        # AsyncPostgresSaver requires an async connection
        conn = await create_async_engine(settings.database_url).connect()
        _checkpointer = AsyncPostgresSaver(conn)
        await _checkpointer.setup()
    return _checkpointer
