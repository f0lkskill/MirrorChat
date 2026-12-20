#!/usr/bin/env python3

"""
EasyWxWorkflow 入口。
最小微信工作流：消息触发回复、定时发送消息。
"""

import sys

from reydb import Database
from reydb.rbuild import DatabaseBuild
from reykit.rschedule import Schedule
from reyserver.rclient import ServerClient
from reywechat import WeChat
from reywechat.rreceive import WeChatMessage

from config import settings

__all__ = ('main',)


def allow_build_without_confirm() -> None:
    """
    自动确认数据库建表 SQL。
    reywechat 内部调用 reydb 建表时会交互式询问，
    自动化运行时无法输入，这里改为直接打印 SQL 并继续。
    """

    def input_confirm_build(self, sql: str) -> None:
        print(sql)

    DatabaseBuild.input_confirm_build = input_confirm_build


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


def build_wechat(db: Database) -> WeChat:
    """
    使用数据库和服务客户端构建 `WeChat` 实例。

    参数
    ----
    db : `Database` 实例。

    返回
    ----
    `WeChat` 实例。
    """

    # 服务客户端。
    sclient = ServerClient(
        settings.server_username,
        settings.server_password,
        url=settings.server_url
    )

    # 微信对象。
    wechat = WeChat(
        db,
        sclient,
        log_dir=settings.log_dir,
        cache_dir=settings.cache_dir,
        send_port=settings.send_port,
        receive_port=settings.receive_port
    )

    return wechat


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


def add_ping_rule(wechat: WeChat) -> None:
    """
    添加示例触发规则：收到 `ping` 时回复 `pong`。

    参数
    ----
    wechat : `WeChat` 实例。
    """

    def reply_ping(message: WeChatMessage) -> None:
        """
        对 `ping` 回复 `pong`，否则继续执行下一条规则。

        参数
        ----
        message : `WeChatMessage` 实例。
        """

        # 判断。
        if message.text.strip().lower() != 'ping':

            # 继续。
            wechat.trigger.continue_()

        # 回复。
        message.reply(
            wechat.SendTypeEnum.TEXT,
            text='pong'
        )

    # 添加规则。
    wechat.trigger_add_rule(reply_ping, level=0, is_reply=True)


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
                user_name = message.user_name
            except BaseException as exc:  # noqa: BLE001
                print(f'获取联系人名称失败：{exc}')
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
                room_name = message.room_name
            except BaseException as exc:  # noqa: BLE001
                print(f'获取群名称失败：{exc}')
                room_name = None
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


def build_schedule(wechat: WeChat, db: Database) -> Schedule:
    """
    构建带有示例任务的调度器。

    参数
    ----
    wechat : `WeChat` 实例。
    db : `Database` 实例。

    返回
    ----
    `Schedule` 实例。
    """

    # 构建。
    schedule = Schedule(db_engine=db.wechat, echo=True)

    # 任务：定时发送文本消息。
    def send_text() -> None:
        """
        向配置的目标发送文本消息。
        """

        wechat.send(
            wechat.SendTypeEnum.TEXT,
            receive_id=settings.send_target, # type: ignore
            text=settings.schedule_text
        )

    # 添加任务。
    if settings.send_target:
        schedule.add_task(
            send_text,
            plan={
                'trigger': 'cron',
                'hour': settings.schedule_hour,
                'minute': settings.schedule_minute
            },
            name='send_text',
            note='定时发送文本消息。'
        )

    return schedule


def main() -> None:
    """
    运行工作流。
    """

    # 构建。
    sys.stdout.reconfigure(line_buffering=True)
    allow_build_without_confirm()
    db = build_database()
    print('正在连接微信客户端...')
    wechat = build_wechat(db)
    print_runtime_info(wechat)
    add_ping_rule(wechat)
    add_contact_record_handler(wechat)
    schedule = build_schedule(wechat, db)

    # 启动。
    wechat.start()
    schedule.run()

    # 保持运行。
    try:
        wechat.keep()
    finally:
        schedule.scheduler.shutdown(wait=False)
        wechat.receive_stop()
        wechat.send_stop()


if __name__ == '__main__':
    main()
