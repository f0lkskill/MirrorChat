#!/usr/bin/env python3

"""
消息入队。
写入数据库的 `message_send` 表，由运行中的工作流发送。
"""

from pathlib import Path
from typing import Literal

from reydb import Database

__all__ = ('SendType', 'enqueue_message', 'main')

type SendType = Literal['text', 'file', 'image', 'video']


def enqueue_message(
    db: Database,
    receive_id: str,
    send_type: SendType,
    text: str | None = None,
    file_path: str | None = None
) -> int:
    """
    把消息写入发送队列。

    参数
    ----
    db : `Database` 实例。
    receive_id : 接收人/群 ID。
    send_type : 消息类型。
    text : 文本内容，`send_type` 为 `text` 时使用。
    file_path : 文件路径，`send_type` 为 `file`/`image` 时使用。

    返回
    ----
    发送 ID。
    """

    # 参数。
    if send_type == 'text':
        if not text:
            raise ValueError('text is required')
        parameter = {'text': text}
    else:
        if not file_path:
            raise ValueError('file_path is required')
        path = Path(file_path).resolve()
        if not path.is_file():
            raise FileNotFoundError(path)
        parameter = {'file_path': str(path)}

    # 写入。
    result = db.wechat.execute.insert(
        'message_send',
        {
            'type': send_type,
            'receive_id': receive_id,
            'parameter': parameter
        },
        returning='send_id'
    )

    return result.scalar()


def main() -> None:
    """
    命令行入口。
    用法:
        python -m sender wxid_xxx "你好"
        python -m sender wxid_xxx --image D:\\a.png
        python -m sender wxid_xxx --file D:\\a.pdf
    """

    import argparse

    from database import build_database

    # 参数。
    parser = argparse.ArgumentParser(description='发送一条微信消息到发送队列。')
    parser.add_argument('receive_id', help='接收人/群 ID')
    parser.add_argument('text', nargs='?', help='文本消息内容')
    parser.add_argument('--file', help='文件路径')
    parser.add_argument('--image', help='图片路径')
    args = parser.parse_args()

    # 校验。
    actions = [
        args.text is not None,
        args.file is not None,
        args.image is not None
    ]
    if sum(actions) != 1:
        parser.error('需要且只能指定文本、--file 或 --image 之一')

    # 类型。
    if args.text is not None:
        send_type: SendType = 'text'
        file_path = None
        text = args.text
    elif args.image is not None:
        send_type = 'image'
        file_path = args.image
        text = None
    else:
        send_type = 'file'
        file_path = args.file
        text = None

    # 入队。
    send_id = enqueue_message(
        build_database(),
        args.receive_id,
        send_type,
        text,
        file_path
    )
    print(f'已加入发送队列，send_id={send_id}')


if __name__ == '__main__':
    main() # type: ignore
