#!/usr/bin/env python3

"""
工作流入口。
连接微信客户端，注册触发器、联系人和定时任务。
"""

import sys
from json import dumps
from pathlib import Path
from time import strftime

from reydb import Database
from reydb.rbuild import DatabaseBuild
from reykit.rschedule import Schedule
from reyserver.rclient import ServerClient
from reywechat import WeChat

from config import PROJECT_ROOT, settings

__all__ = ('setup_workflow', 'stop_workflow', 'main')


def allow_build_without_confirm() -> None:
    """
    自动确认数据库建表 SQL。
    reywechat 内部调用 reydb 建表时会交互式询问，
    自动化运行时无法输入，这里改为直接打印 SQL 并继续。
    """

    def input_confirm_build(self, sql: str) -> None:
        print(sql)

    DatabaseBuild.input_confirm_build = input_confirm_build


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


def write_runtime_info(wechat: WeChat) -> None:
    """
    把登录信息写入运行时状态文件，供 Web 管理服务读取。

    参数
    ----
    wechat : `WeChat` 实例。
    """

    # 信息。
    info = wechat.client.login_info or {}
    data = {
        'login_info': info,
        'update_time': strftime('%Y-%m-%d %H:%M:%S')
    }

    # 写入。
    dir_path = PROJECT_ROOT / '.local'
    dir_path.mkdir(parents=True, exist_ok=True)
    file_path = dir_path / 'runtime.json'
    file_path.write_text(
        dumps(data, ensure_ascii=False, indent=2),
        encoding='utf-8'
    )


def setup_workflow() -> tuple[WeChat, Schedule]:
    """
    连接微信并启动工作流组件。

    返回
    ----
    `WeChat` 实例和 `Schedule` 实例。
    """

    # 导入。
    from database import build_database
    from .contact import (
        add_contact_record_handler,
        add_raw_callback_handler,
        cache_avatars,
        print_runtime_info
    )
    from .schedule import build_schedule
    from .trigger import add_ping_rule

    # 构建。
    sys.stdout.reconfigure(line_buffering=True, errors='replace')
    sys.stderr.reconfigure(errors='replace')
    allow_build_without_confirm()
    db = build_database()
    print('正在连接微信客户端...')
    wechat = build_wechat(db)
    print_runtime_info(wechat)
    write_runtime_info(wechat)
    cache_avatars(wechat)
    add_ping_rule(wechat)
    add_contact_record_handler(wechat)
    add_raw_callback_handler(wechat)
    schedule = build_schedule(wechat, db)

    # 启动。
    wechat.start()
    schedule.run()

    return wechat, schedule


def stop_workflow(wechat: WeChat, schedule: Schedule) -> None:
    """
    停止工作流组件。

    参数
    ----
    wechat : `WeChat` 实例。
    schedule : `Schedule` 实例。
    """

    schedule.scheduler.shutdown(wait=False)
    wechat.receive_stop()
    wechat.send_stop()


def main() -> None:
    """
    运行工作流。
    """

    # 启动。
    wechat, schedule = setup_workflow()

    # 保持运行。
    try:
        wechat.keep()
    finally:
        stop_workflow(wechat, schedule)


if __name__ == '__main__':
    main()
