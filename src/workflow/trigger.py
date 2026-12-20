#!/usr/bin/env python3

"""
消息触发规则。
"""

from reywechat import WeChat
from reywechat.rreceive import WeChatMessage

__all__ = ('add_ping_rule',)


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
