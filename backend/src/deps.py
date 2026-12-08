from typing import AsyncGenerator
from sqlalchemy.ext.asyncio import AsyncSession
from src.db.engine import async_session_maker


async def get_db() -> AsyncGenerator[AsyncSession, None]:
    """Yield a database session. Let HTTP/auth exceptions propagate naturally."""
    async with async_session_maker() as session:
        yield session
