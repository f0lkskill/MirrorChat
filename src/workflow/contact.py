#!/usr/bin/env python3

"""
联系人处理。
查询、打印和记录微信联系人/群聊。
"""

from reydb import Database
from reywechat import WeChat
from reywechat.rreceive import WeChatMessage, WechatReceiver

from avatar import cache_avatar, ensure_avatar_table, get_avatar

__all__ = (
    'print_runtime_info',
    'cache_avatars',
    'add_contact_record_handler',
    'record_raw_callback',
    'add_raw_callback_handler'
)


def print_runtime_info(wechat: WeChat, limit: int = 20) -> None:
    """
    打印登录信息和已缓存联系人。

    参数
    ----
    wechat : `WeChat` 实例。
    limit : 每张表最多打印的联系人数量。
    """

    # 登录信息。
    info = wechat.client.login_info
    if info is None:
        print('未登录。')
        return
    print(f"已登录 : {info['name']} ({info['id']}) 账号={info['account']}")

    # 联系人。
    engine = wechat.db.db.wechat
    try:
        users = engine.execute.select(
            'contact_user',
            ['user_id', 'name'],
            order='"create_time" DESC',
            limit=limit
        ).to_table()
        rooms = engine.execute.select(
            'contact_room',
            ['room_id', 'name'],
            order='"create_time" DESC',
            limit=limit
        ).to_table()
    except BaseException as exc:  # noqa: BLE001
        print(f'读取联系人失败：{exc}')
        return

    # 打印。
    print(f'已缓存联系人（最近 {limit} 条）：好友={len(users)}，群={len(rooms)}')
    for item in users:
        print(f"  好友 | {item['name'] or '-'} | {item['user_id']}")
    for item in rooms:
        print(f"  群聊 | {item['name'] or '-'} | {item['room_id']}")


def cache_avatars(wechat: WeChat, limit: int = 50) -> None:
    """
    缓存当前账号和已知联系人的头像。
    头像会下载到本地，Web 管理台通过 `/api/avatar` 读取。

    参数
    ----
    wechat : `WeChat` 实例。
    limit : 每张表最多处理的数量。
    """

    # 表。
    db = wechat.db.db
    ensure_avatar_table(db)

    # 当前账号。
    info = wechat.client.login_info or {}
    head_image = info.get('head_image')
    if info.get('id'):
        db.wechat.execute.insert(
            'contact_user',
            {'user_id': info['id'], 'name': info.get('name')},
            'user_id',
            'update',
            update_time=':NOW()'
        )
        if head_image:
            cache_avatar(db, info['id'], head_image)

    # 联系人。
    for table, key in (('contact_user', 'user_id'), ('contact_room', 'room_id')):
        try:
            rows = db.wechat.execute.select(table, [key], limit=limit).to_table()
        except BaseException:  # noqa: BLE001
            continue
        for row in rows:
            contact_id = row[key]
            if get_avatar(db, contact_id) is not None:
                continue
            try:
                contact_info = wechat.client.get_contact_info(contact_id)
            except BaseException:  # noqa: BLE001
                continue
            cache_avatar(
                db,
                contact_id,
                contact_info.get('avatar') or contact_info.get('small_avatar')
            )


def add_contact_record_handler(wechat: WeChat) -> None:
    """
    记录每条消息的发送者和群聊到联系人表。
    reywechat 没有提供“获取全部联系人”的接口，
    只能按 ID 查询，或像这样在收到消息时逐个保存。
    """

    def record_contact(message: WeChatMessage) -> None:
        """
        保存消息相关的联系人信息。

        参数
        ----
        message : `WeChatMessage` 实例。
        """

        engine = wechat.db.db.wechat
        user_name = None

        # 好友。
        if message.user:
            try:
                user_info = message.user_info
                user_name = user_info['name']
                cache_avatar(
                    wechat.db.db,
                    message.user,
                    user_info['avatar'] or user_info['small_avatar']
                )
            except BaseException as exc:  # noqa: BLE001
                print(f'获取联系人信息失败：{exc}')
            engine.execute.insert(
                'contact_user',
                {'user_id': message.user, 'name': user_name},
                'user_id',
                'update',
                update_time=':NOW()'
            )

        # 群聊。
        if message.room:
            try:
                room_name = message.room_info['name']
            except BaseException as exc:  # noqa: BLE001
                print(f'获取群名称失败：{exc}')
                room_name = None
            try:
                room_info = wechat.client.get_contact_info(message.room)
                cache_avatar(
                    wechat.db.db,
                    message.room,
                    room_info.get('avatar') or room_info.get('small_avatar')
                )
            except BaseException as exc:  # noqa: BLE001
                print(f'获取群头像失败：{exc}')
            engine.execute.insert(
                'contact_room',
                {'room_id': message.room, 'name': room_name},
                'room_id',
                'update',
                update_time=':NOW()'
            )

            # 群成员。
            if message.user:
                engine.execute.insert(
                    'contact_room_user',
                    {
                        'room_id': message.room,
                        'user_id': message.user,
                        'name': user_name
                    },
                    ['room_id', 'user_id'],
                    'update',
                    update_time=':NOW()'
                )

    # 添加处理器。
    wechat.receive_add_handler(record_contact)


def record_raw_callback(db: Database, params: dict) -> None:
    """
    把 reywechat 未处理的原始回调写入联系人表。
    群成员列表（11200）和群信息（11100）不会生成 `WeChatMessage`，
    默认会被丢弃，这里单独入库并缓存群头像。

    参数
    ----
    db : `Database` 实例。
    params : 回调参数。
    """

    data = params.get('data') or {}
    engine = db.wechat

    try:
        match params.get('type'):

            # 登录信息。
            case 11025:
                user_id = data.get('wxid')
                if user_id:
                    engine.execute.insert(
                        'contact_user',
                        {'user_id': user_id, 'name': data.get('nickname')},
                        'user_id',
                        'update',
                        update_time=':NOW()'
                    )
                    cache_avatar(db, user_id, data.get('avatar'))

            # 联系人信息。
            case 11034:
                contact_id = data.get('wxid')
                if contact_id:
                    name = data.get('remark') or data.get('nickname')
                    table = 'contact_room' if contact_id.endswith('@chatroom') else 'contact_user'
                    key = 'room_id' if table == 'contact_room' else 'user_id'
                    engine.execute.insert(
                        table,
                        {key: contact_id, 'name': name},
                        key,
                        'update',
                        update_time=':NOW()'
                    )
                    cache_avatar(
                        db,
                        contact_id,
                        data.get('avatar') or data.get('small_avatar')
                    )

            # 群信息。
            case 11100:
                room_id = data.get('room_wxid')
                if room_id:
                    engine.execute.insert(
                        'contact_room',
                        {'room_id': room_id, 'name': data.get('nickname')},
                        'room_id',
                        'update',
                        update_time=':NOW()'
                    )
                    cache_avatar(db, room_id, data.get('avatar'))

            # 群成员列表。
            case 11200:
                room_id = data.get('room_wxid')
                if room_id:
                    for member in data.get('member_list') or []:
                        user_id = member.get('wxid')
                        if not user_id:
                            continue
                        name = member.get('display_name') or member.get('nickname')
                        engine.execute.insert(
                            'contact_user',
                            {'user_id': user_id, 'name': member.get('nickname') or name},
                            'user_id',
                            'update',
                            update_time=':NOW()'
                        )
                        engine.execute.insert(
                            'contact_room_user',
                            {
                                'room_id': room_id,
                                'user_id': user_id,
                                'name': name
                            },
                            ['room_id', 'user_id'],
                            'update',
                            update_time=':NOW()'
                        )
    except BaseException as exc:  # noqa: BLE001
        print(f'处理原始回调失败：{exc}')


def add_raw_callback_handler(wechat: WeChat) -> None:
    """
    接管 `WechatReceiver.handle_callback_params`，
    在原生逻辑之前保存原始回调。

    参数
    ----
    wechat : `WeChat` 实例。
    """

    db = wechat.db.db
    original = WechatReceiver.handle_callback_params

    def handle_callback_params(self, params):
        """
        处理原始回调后再交给原方法。

        参数
        ----
        params : 回调参数。
        """

        record_raw_callback(db, params)

        return original(self, params)

    # 替换方法。
    WechatReceiver.handle_callback_params = handle_callback_params

