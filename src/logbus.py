#!/usr/bin/env python3

"""
全局日志系统。
把工作流、插件和 Web 服务的日志统一收集到内存环形缓冲区，
供前端终端面板实时读取；同时保留 `print` 行为。
"""

from collections import deque
from datetime import datetime
import re
from threading import Lock
from typing import Any

__all__ = (
    'LogBus',
    'log_bus',
    'bind_stdout',
    'unbind_stdout',
    'LEVEL_COLORS'
)

# 日志级别对应的前端颜色。
LEVEL_COLORS: dict[str, str] = {
    'DEBUG': 'muted',
    'INFO': 'info',
    'SUCCESS': 'success',
    'WARN': 'warn',
    'ERROR': 'error',
    'PLUGIN': 'plugin',
    'SYSTEM': 'system'
}


class _LogStream:
    """
    把 stdout/stderr 的写入转发到日志总线。
    """

    def __init__(self, bus: 'LogBus', level: str, original: Any) -> None:
        self.bus = bus
        self.level = level
        self.original = original
        self._buffer = ''

    def write(self, text: str) -> int:
        """
        写入文本，按行切分后推送到总线。

        参数
        ----
        text : 文本。

        返回
        ----
        写入长度。
        """

        try:
            self.original.write(text)
        except BaseException:  # noqa: BLE001
            pass

        if not text:
            return 0
        self._buffer += text
        while '\n' in self._buffer:
            line, self._buffer = self._buffer.split('\n', 1)
            self._push(line)
        return len(text)

    def _push(self, line: str) -> None:
        """
        推送单行日志。
        """

        line = line.rstrip('\r')
        if not line.strip():
            return
        # 过滤 Web 服务的访问日志，避免轮询接口产生日志风暴。
        if re.search(r'\s-\s-\s\[[^\]]*\]\s"(GET|POST|PUT|DELETE|HEAD|OPTIONS)\s', line):
            return
        level = self.level
        if 'Traceback' in line or 'Error' in line or '错误' in line or '失败' in line:
            level = 'ERROR'
        self.bus.push(line, level)

    def flush(self) -> None:
        """
        刷新原始流。
        """

        try:
            self.original.flush()
        except BaseException:  # noqa: BLE001
            pass

    def isatty(self) -> bool:
        """
        是否为终端。
        """

        return False

    def fileno(self) -> int:
        """
        文件描述符。
        """

        try:
            return self.original.fileno()
        except BaseException:  # noqa: BLE001
            return 0

    def reconfigure(self, *args: Any, **kwargs: Any) -> None:
        """
        兼容 `sys.stdout.reconfigure`。
        """

        try:
            self.original.reconfigure(*args, **kwargs)
        except BaseException:  # noqa: BLE001
            pass


class LogBus:
    """
    日志总线。
    保存最近若干条日志，支持按 id 增量读取。
    """

    def __init__(self, maxlen: int = 1000) -> None:
        self._logs: deque[dict[str, Any]] = deque(maxlen=maxlen)
        self._lock = Lock()
        self._seq = 0

    def push(self, message: str, level: str = 'INFO', source: str = 'system') -> dict[str, Any]:
        """
        写入一条日志。

        参数
        ----
        message : 日志内容。
        level : 日志级别。
        source : 来源。

        返回
        ----
        日志记录。
        """

        with self._lock:
            self._seq += 1
            item = {
                'id': self._seq,
                'time': datetime.now().strftime('%Y-%m-%d %H:%M:%S'),
                'level': level,
                'source': source,
                'message': str(message)
            }
            self._logs.append(item)

        return item

    def query(self, after: int = 0, limit: int = 200, level: str | None = None) -> list[dict[str, Any]]:
        """
        查询日志。

        参数
        ----
        after : 只返回 id 大于该值的日志。
        limit : 最多返回条数。
        level : 只返回指定级别。

        返回
        ----
        日志列表。
        """

        with self._lock:
            items = [
                item for item in self._logs
                if item['id'] > after and (level is None or item['level'] == level)
            ]
            return items[-limit:]

    def clear(self) -> None:
        """
        清空日志。
        """

        with self._lock:
            self._logs.clear()


log_bus = LogBus()


def bind_stdout() -> None:
    """
    把 stdout/stderr 绑定到日志总线。
    """

    import sys

    if isinstance(sys.stdout, _LogStream):
        return
    sys.stdout = _LogStream(log_bus, 'INFO', sys.stdout)
    # stderr 也按 INFO 记录，只有明显错误行才升级为 ERROR。
    sys.stderr = _LogStream(log_bus, 'INFO', sys.stderr)
    log_bus.push('日志总线已启动', 'SYSTEM')


def unbind_stdout() -> None:
    """
    恢复 stdout/stderr。
    """

    import sys

    if isinstance(sys.stdout, _LogStream):
        sys.stdout = sys.stdout.original
    if isinstance(sys.stderr, _LogStream):
        sys.stderr = sys.stderr.original
