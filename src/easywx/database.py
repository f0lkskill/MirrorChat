#!/usr/bin/env python3

"""
EasyWxWorkflow 数据库构建。
"""

from reydb import Database

from .config import settings

__all__ = ('build_database',)


def build_database() -> Database:
    """
    构建带有 `wechat` 数据库引擎的数据库对象。

    返回
    ----
    `Database` 实例。
    """

    # 构建。
    db = Database()
    db(
        'wechat',
        host=settings.db_host,
        port=settings.db_port,
        username=settings.db_username,
        password=settings.db_password,
        database=settings.db_database
    )

    return db
