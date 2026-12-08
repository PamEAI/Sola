"""本体文件与数据库记录的持久化管理。"""

import os
import shutil
from datetime import datetime
from typing import Optional

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from src.config import settings
from src.db.models import Ontology

ONTOLOGY_DIR = os.path.join(settings.data_dir, "ontologies")


def _ensure_data_dir() -> None:
    os.makedirs(ONTOLOGY_DIR, exist_ok=True)


def get_builtin_ontology_path(name: str) -> str:
    """获取内置本体在数据目录的目标路径。"""
    _ensure_data_dir()
    return os.path.join(ONTOLOGY_DIR, f"{name}.ttl")


async def ensure_builtin_ontology(
    db: AsyncSession,
    name: str,
    namespace: str,
    source_file: str,
    description: str = "",
) -> Optional[Ontology]:
    """将内置本体文件复制到数据目录，并在数据库中创建/更新记录。

    Args:
        db: 数据库会话
        name: 本体名称，如 "contract-review"
        namespace: 本体命名空间 IRI
        source_file: 源码包中的本体文件路径
        description: 描述
    """
    _ensure_data_dir()
    target_path = get_builtin_ontology_path(name)

    try:
        if not os.path.exists(target_path) or (
            os.path.getmtime(source_file) > os.path.getmtime(target_path)
        ):
            shutil.copy2(source_file, target_path)
    except Exception as e:
        # 若复制失败（如只读环境），仍尝试使用源文件
        import logging
        logging.getLogger(__name__).warning(f"复制内置本体失败，将直接使用源文件: {e}")
        target_path = source_file

    result = await db.execute(select(Ontology).where(Ontology.namespace == namespace))
    existing = result.scalar_one_or_none()

    if existing:
        existing.file_path = target_path
        existing.updated_at = datetime.utcnow()
        ontology = existing
    else:
        ontology = Ontology(
            name=name,
            namespace=namespace,
            version="1.0.0",
            file_path=target_path,
            description=description,
            status="active",
            is_system=True,
        )
        db.add(ontology)

    await db.commit()
    await db.refresh(ontology)
    return ontology
