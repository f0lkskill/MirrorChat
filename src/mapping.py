#!/usr/bin/env python3

"""
发送映射管理。
把常用联系人/群保存为名称映射，发送时可以直接使用名称。
"""

from reydb import Database

__all__ = (
    'ensure_mapping_table',
    'list_mappings',
    'get_mapping',
    'add_mapping',
    'update_mapping',
    'delete_mapping'
)

CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS "send_mapping" (
    "id" SERIAL PRIMARY KEY,
    "name" VARCHAR(100) NOT NULL UNIQUE,
    "receive_id" VARCHAR(31) NOT NULL,
    "note" TEXT,
    "create_time" TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    "update_time" TIMESTAMP
)
"""


def ensure_mapping_table(db: Database) -> None:
    """
    确保映射表存在。

    参数
    ----
    db : `Database` 实例。
    """

    db.wechat.execute(CREATE_TABLE_SQL)


def list_mappings(db: Database) -> list[dict]:
    """
    查询全部映射。

    参数
    ----
    db : `Database` 实例。

    返回
    ----
    映射记录列表。
    """

    result = db.wechat.execute.select(
        'send_mapping',
        order='"id"'
    )

    return result.to_table()


def get_mapping(db: Database, mapping_id: int) -> dict | None:
    """
    按 ID 查询映射。

    参数
    ----
    db : `Database` 实例。
    mapping_id : 映射 ID。

    返回
    ----
    映射记录，或 `None`。
    """

    result = db.wechat.execute.select(
        'send_mapping',
        where=f'"id" = {int(mapping_id)}'
    )
    table = result.to_table()

    return table[0] if table else None


def add_mapping(db: Database, name: str, receive_id: str, note: str | None = None) -> int:
    """
    新增映射。

    参数
    ----
    db : `Database` 实例。
    name : 映射名称。
    receive_id : 联系人/群 ID。
    note : 备注。

    返回
    ----
    映射 ID。
    """

    result = db.wechat.execute.insert(
        'send_mapping',
        {
            'name': name,
            'receive_id': receive_id,
            'note': note
        },
        returning='id'
    )

    return result.scalar() # type: ignore


def update_mapping(
    db: Database,
    mapping_id: int,
    name: str,
    receive_id: str,
    note: str | None = None
) -> None:
    """
    修改映射。

    参数
    ----
    db : `Database` 实例。
    mapping_id : 映射 ID。
    name : 映射名称。
    receive_id : 联系人/群 ID。
    note : 备注。
    """

    db.wechat.execute(
        'UPDATE "send_mapping"\n'
        'SET "name" = :name, "receive_id" = :receive_id, "note" = :note, "update_time" = NOW()\n'
        'WHERE "id" = :id',
        name=name,
        receive_id=receive_id,
        note=note,
        id=int(mapping_id)
    )


def delete_mapping(db: Database, mapping_id: int) -> None:
    """
    删除映射。

    参数
    ----
    db : `Database` 实例。
    mapping_id : 映射 ID。
    """

    db.wechat.execute(
        'DELETE FROM "send_mapping" WHERE "id" = :id',
        id=int(mapping_id)
    )
