#!/usr/bin/env python3

"""
联系人头像缓存。
把微信头像 URL 下载到本地，并记录到 `contact_avatar` 表。
"""

from hashlib import md5
from pathlib import Path
from urllib.request import urlopen

from reydb import Database

from config import PROJECT_ROOT, settings

__all__ = (
    'AVATAR_DIR',
    'ensure_avatar_table',
    'get_avatar',
    'avatar_map',
    'cache_avatar'
)

AVATAR_DIR = PROJECT_ROOT / settings.cache_dir / 'avatar'

CREATE_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS "contact_avatar" (
    "contact_id" VARCHAR(64) PRIMARY KEY,
    "url" TEXT,
    "file_path" TEXT NOT NULL,
    "update_time" TIMESTAMP
)
"""


def ensure_avatar_table(db: Database) -> None:
    """
    确保头像表存在。

    参数
    ----
    db : `Database` 实例。
    """

    db.wechat.execute(CREATE_TABLE_SQL)


def get_avatar(db: Database, contact_id: str) -> dict | None:
    """
    查询联系人头像记录。

    参数
    ----
    db : `Database` 实例。
    contact_id : 联系人/群 ID。

    返回
    ----
    头像记录，或 `None`。
    """

    result = db.wechat.execute.select(
        'contact_avatar',
        where='"contact_id" = :contact_id',
        contact_id=contact_id
    )
    table = result.to_table()

    return table[0] if table else None


def avatar_map(db: Database) -> dict[str, str]:
    """
    查询全部有效头像。

    参数
    ----
    db : `Database` 实例。

    返回
    ----
    联系人 ID 到头像文件路径的字典。
    """

    table = db.wechat.execute.select('contact_avatar').to_table()
    data = {}
    for item in table:
        path = Path(item['file_path'])
        if path.is_file():
            data[item['contact_id']] = str(path)

    return data


def cache_avatar(db: Database, contact_id: str, url: str | None) -> str | None:
    """
    下载并缓存头像。

    参数
    ----
    db : `Database` 实例。
    contact_id : 联系人/群 ID。
    url : 头像 URL。

    返回
    ----
    本地头像路径，失败时返回 `None`。
    """

    if not url:
        return None

    # 已缓存。
    old = get_avatar(db, contact_id)
    if old and old['url'] == url and Path(old['file_path']).is_file():
        return old['file_path']

    # 下载。
    try:
        with urlopen(url, timeout=8) as response:
            data = response.read()
            subtype = response.headers.get_content_subtype() or 'jpeg'
    except BaseException:  # noqa: BLE001
        return None

    # 保存。
    suffix = 'jpg' if subtype in ('jpeg', 'jpg') else subtype
    AVATAR_DIR.mkdir(parents=True, exist_ok=True)
    file_path = AVATAR_DIR / f'{md5(url.encode()).hexdigest()}.{suffix}'
    file_path.write_bytes(data)

    # 记录。
    db.wechat.execute(
        'INSERT INTO "contact_avatar" ("contact_id", "url", "file_path", "update_time")\n'
        'VALUES (:contact_id, :url, :file_path, NOW())\n'
        'ON CONFLICT ("contact_id") DO UPDATE\n'
        'SET "url" = EXCLUDED."url", "file_path" = EXCLUDED."file_path", "update_time" = NOW()',
        contact_id=contact_id,
        url=url,
        file_path=str(file_path)
    )

    return str(file_path)
