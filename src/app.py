#!/usr/bin/env python3

"""
MirrorChat 统一入口。
在同一进程中启动微信工作流和 Bottle Web 管理服务。
"""

from bottle import run
import traceback

from config import settings
from logbus import bind_stdout, log_bus
from server.app import app, get_db, set_wechat, set_plugins
from workflow.app import setup_workflow, stop_workflow

__all__ = ('main',)


def main() -> None:
    """
    启动工作流和 Web 服务。
    """

    # 绑定日志总线（在一切输出之前）。
    bind_stdout()

    # 工作流。
    wechat = None
    schedule = None
    plugins = None
    try:
        wechat, schedule, plugins = setup_workflow()
        set_wechat(wechat)
        set_plugins(plugins)
        log_bus.push('工作流与插件系统已就绪', 'SUCCESS', source='system')
    except BaseException as exc:  # noqa: BLE001
        traceback.print_exc()
        print(f'工作流启动失败：{exc}')

    # Web 服务。
    get_db()
    try:
        print(f'Web 管理服务：http://{settings.web_host}:{settings.web_port}')
        run(
            app,
            host=settings.web_host,
            port=settings.web_port,
            debug=False,
            quiet=False
        )
    finally:
        if wechat is not None and schedule is not None:
            stop_workflow(wechat, schedule, plugins)


if __name__ == '__main__':
    main()
