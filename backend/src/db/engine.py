import os

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect
from sqlalchemy.ext.asyncio import create_async_engine, async_sessionmaker, AsyncSession
from src.config import settings
from src.db.base import Base

engine = create_async_engine(
    settings.database_url,
    pool_size=settings.database_pool_size,
    max_overflow=settings.database_max_overflow,
    echo=settings.env == "development",
)

async_session_maker = async_sessionmaker(
    engine,
    class_=AsyncSession,
    expire_on_commit=False,
    autoflush=False,
)


async def get_db() -> AsyncSession:
    async with async_session_maker() as session:
        try:
            yield session
        finally:
            await session.close()


import logging

logger = logging.getLogger(__name__)

def _alembic_config() -> Config:
    alembic_ini = os.path.abspath(
        os.path.join(os.path.dirname(__file__), "..", "..", "alembic.ini")
    )
    return Config(alembic_ini)


def _has_alembic_version(conn) -> bool:
    return inspect(conn).has_table("alembic_version")


def _create_and_stamp(conn) -> None:
    Base.metadata.create_all(conn)
    cfg = _alembic_config()
    cfg.attributes["connection"] = conn
    command.stamp(cfg, "head")


async def init_db():
    try:
        async with engine.begin() as conn:
            has_alembic = await conn.run_sync(_has_alembic_version)
            if has_alembic:
                logger.info("Alembic version table exists; skipping create_all")
            else:
                await conn.run_sync(_create_and_stamp)
                logger.info("Database initialized and stamped to head")

        # Seed default models and route configs for fresh installs
        async with async_session_maker() as session:
            try:
                from src.db.seed import seed_defaults
                await seed_defaults(session)
                logger.info("Default data seeded")
            except Exception as e:
                logger.warning(f"Default data seeding failed: {e}")
                await session.rollback()
    except Exception as e:
        logger.warning(f"Database initialization failed (expected if DB is not running): {e}")
