#!/usr/bin/env python3

"""
微信 Hook 程序。
必须在 32 位 Python 环境中运行，并配合
32 位微信客户端 4.1.2.17 版本使用。

安装 : pip install reywechat-hook
运行 : python hook.py
"""

from threading import Event

from reywechat_hook import WeChatHook

__all__ = ()


def main() -> None:
    """
    启动 Hook 端口通信服务。
    """

    hook = WeChatHook()
    hook.start_socket()

    # 保持 Hook 进程运行。
    try:
        Event().wait()
    except KeyboardInterrupt:
        pass


if __name__ == '__main__':
    main()
