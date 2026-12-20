#!/usr/bin/env python3

"""
定时任务。
"""

from reydb import Database
from reykit.rschedule import Schedule
from reywechat import WeChat

from config import settings

__all__ = ('build_schedule',)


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
            receive_id=settings.send_target,  # type: ignore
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
