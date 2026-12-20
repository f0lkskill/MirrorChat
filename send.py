#!/usr/bin/env python3

"""
命令行发送微信消息。
只写入数据库的 `message_send` 表，由正在运行的 `main.py` 实际发送。

用法:
    python send.py wxid_xxx "你好"
    python send.py wxid_xxx --file D:\\a.pdf
    python send.py wxid_xxx --image D:\\a.png
"""

import argparse
from pathlib import Path

from database import build_database

__all__ = ('main',)


def main() -> None:
    """
    解析参数并写入发送队列。
    """

    # 参数。
    parser = argparse.ArgumentParser(description='发送一条微信消息到发送队列。')
    parser.add_argument('receive_id', help='接收人/群 ID，例如 wxid_xxx 或 xxx@chatroom')
    parser.add_argument('text', nargs='?', help='文本消息内容')
    parser.add_argument('--file', help='文件路径')
    parser.add_argument('--image', help='图片路径')
    parser.add_argument('--dry-run', action='store_true', help='只打印将要写入的数据')
    args = parser.parse_args()

    # 校验。
    actions = [
        args.text is not None,
        args.file is not None,
        args.image is not None
    ]
    if sum(actions) != 1:
        parser.error('需要且只能指定文本、--file 或 --image 之一')

    # 数据。
    if args.text is not None:
        data = {
            'type': 'text',
            'receive_id': args.receive_id,
            'parameter': {'text': args.text}
        }
    elif args.file is not None:
        data = {
            'type': 'file',
            'receive_id': args.receive_id,
            'parameter': {'file_path': str(Path(args.file).resolve())}
        }
    else:
        data = {
            'type': 'image',
            'receive_id': args.receive_id,
            'parameter': {'file_path': str(Path(args.image).resolve())}
        }

    # 预演。
    if args.dry_run:
        print(data)
        return

    # 写入。
    db = build_database()
    result = db.wechat.execute.insert(
        'message_send',
        data,
        returning='send_id'
    )
    send_id = result.scalar()
    print(f'已加入发送队列，send_id={send_id}')


if __name__ == '__main__':
    main()
