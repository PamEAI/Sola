"""迁移脚本：将历史数据的 user_id NULL 值批量填充给管理员用户。

使用方法：
    cd backend
    python scripts/migrate_user_id.py

注意：
    - 此脚本会将所有 user_id 为 NULL 的 Document、Folder、Task 记录分配给第一个 admin 用户
    - 如果没有 admin 用户，脚本会报错退出
    - 建议在执行前备份数据库
"""

import asyncio
import sys
import os

# 添加项目根目录到 Python 路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from src.db.engine import async_session_maker
from src.db.models import User, Document, Folder, Task


async def get_admin_user(db: AsyncSession) -> User:
    """获取第一个 admin 用户。"""
    result = await db.execute(
        select(User).where(User.role == "admin", User.is_active == True).order_by(User.created_at)
    )
    admin = result.scalar_one_or_none()
    if not admin:
        raise ValueError("未找到 admin 用户，请先创建一个 admin 用户")
    return admin


async def migrate_documents(db: AsyncSession, admin_id: str) -> int:
    """迁移 documents 表中 user_id 为 NULL 的记录。"""
    result = await db.execute(
        select(Document).where(Document.user_id.is_(None))
    )
    documents = result.scalars().all()
    
    if not documents:
        return 0
    
    # 批量更新
    await db.execute(
        update(Document)
        .where(Document.user_id.is_(None))
        .values(user_id=admin_id)
    )
    await db.commit()
    
    return len(documents)


async def migrate_folders(db: AsyncSession, admin_id: str) -> int:
    """迁移 folders 表中 user_id 为 NULL 的记录。"""
    result = await db.execute(
        select(Folder).where(Folder.user_id.is_(None))
    )
    folders = result.scalars().all()
    
    if not folders:
        return 0
    
    # 批量更新
    await db.execute(
        update(Folder)
        .where(Folder.user_id.is_(None))
        .values(user_id=admin_id)
    )
    await db.commit()
    
    return len(folders)


async def migrate_tasks(db: AsyncSession, admin_id: str) -> int:
    """迁移 tasks 表中 user_id 为 NULL 的记录。"""
    result = await db.execute(
        select(Task).where(Task.user_id.is_(None))
    )
    tasks = result.scalars().all()
    
    if not tasks:
        return 0
    
    # 批量更新
    await db.execute(
        update(Task)
        .where(Task.user_id.is_(None))
        .values(user_id=admin_id)
    )
    await db.commit()
    
    return len(tasks)


async def main():
    """主函数：执行迁移。"""
    print("开始迁移 user_id NULL 数据...")
    
    async with async_session_maker() as db:
        try:
            # 1. 获取 admin 用户
            admin = await get_admin_user(db)
            print(f"✓ 找到 admin 用户: {admin.username} (ID: {admin.id})")
            
            # 2. 迁移 documents
            doc_count = await migrate_documents(db, admin.id)
            print(f"✓ 迁移 documents: {doc_count} 条记录")
            
            # 3. 迁移 folders
            folder_count = await migrate_folders(db, admin.id)
            print(f"✓ 迁移 folders: {folder_count} 条记录")
            
            # 4. 迁移 tasks
            task_count = await migrate_tasks(db, admin.id)
            print(f"✓ 迁移 tasks: {task_count} 条记录")
            
            # 总结
            total = doc_count + folder_count + task_count
            if total == 0:
                print("\n没有需要迁移的数据。")
            else:
                print(f"\n迁移完成！共迁移 {total} 条记录到 admin 用户 ({admin.username})。")
                
        except Exception as e:
            print(f"\n✗ 迁移失败: {e}")
            await db.rollback()
            sys.exit(1)


if __name__ == "__main__":
    asyncio.run(main())