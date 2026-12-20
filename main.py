#!/usr/bin/env python3

"""
EasyWxWorkflow entry point.
A minimal WeChat workflow: reply trigger and scheduled message sending.
"""

from reydb import Database
from reykit.rschedule import Schedule
from reyserver.rclient import ServerClient
from reywechat import WeChat
from reywechat.rreceive import WeChatMessage

from config import settings

__all__ = ('main',)


def build_database() -> Database:
    """
    Build the database with the `wechat` engine.

    Returns
    -------
    `Database` instance.
    """

    # Build.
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
    Build the `WeChat` instance with database and server client.

    Parameters
    ----------
    db : `Database` instance.

    Returns
    -------
    `WeChat` instance.
    """

    # Server client.
    sclient = ServerClient(
        settings.server_username,
        settings.server_password,
        url=settings.server_url
    )

    # WeChat.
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
    Print login information and cached contacts.

    Parameters
    ----------
    wechat : `WeChat` instance.
    limit : Maximum number of contacts to print per table.
    """

    # Login.
    info = wechat.client.login_info
    if info is None:
        print('Not logged in.')
        return
    print(f"Logged in : {info['name']} ({info['id']}) account={info['account']}")

    # Contact.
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
        print(f'Read contacts failed: {exc}')
        return

    # Print.
    print(f'Contacts cached (last {limit}): user={len(users)}, room={len(rooms)}')
    for item in users:
        print(f"  user | {item['name'] or '-'} | {item['user_id']}")
    for item in rooms:
        print(f"  room | {item['name'] or '-'} | {item['room_id']}")


def add_ping_rule(wechat: WeChat) -> None:
    """
    Add an example trigger rule: reply `pong` when receiving `ping`.

    Parameters
    ----------
    wechat : `WeChat` instance.
    """

    def reply_ping(message: WeChatMessage) -> None:
        """
        Reply `pong` to `ping`, continue to next rule otherwise.

        Parameters
        ----------
        message : `WeChatMessage` instance.
        """

        # Judge.
        if message.text.strip().lower() != 'ping':

            # Continue.
            wechat.trigger.continue_()

        # Reply.
        message.reply(
            wechat.SendTypeEnum.TEXT,
            text='pong'
        )

    # Add rule.
    wechat.trigger_add_rule(reply_ping, level=0, is_reply=True)


def build_schedule(wechat: WeChat, db: Database) -> Schedule:
    """
    Build the scheduler with an example task.

    Parameters
    ----------
    wechat : `WeChat` instance.
    db : `Database` instance.

    Returns
    -------
    `Schedule` instance.
    """

    # Build.
    schedule = Schedule(db_engine=db.wechat, echo=True)

    # Task: send text message on schedule.
    def send_text() -> None:
        """
        Send text message to the configured target.
        """

        wechat.send(
            wechat.SendTypeEnum.TEXT,
            receive_id=settings.send_target, # type: ignore
            text=settings.schedule_text
        )

    # Add task.
    if settings.send_target:
        schedule.add_task(
            send_text,
            plan={
                'trigger': 'cron',
                'hour': settings.schedule_hour,
                'minute': settings.schedule_minute
            },
            name='send_text',
            note='Send text message on schedule.'
        )

    return schedule


def main() -> None:
    """
    Run the workflow.
    """

    # Build.
    db = build_database()
    print('Connecting WeChat client...')
    wechat = build_wechat(db)
    print_runtime_info(wechat)
    add_ping_rule(wechat)
    schedule = build_schedule(wechat, db)

    # Start.
    wechat.start()
    schedule.run()

    # Keep running.
    try:
        wechat.keep()
    finally:
        schedule.scheduler.shutdown(wait=False)
        wechat.receive_stop()
        wechat.send_stop()


if __name__ == '__main__':
    main()
