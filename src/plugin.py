#!/usr/bin/env python3

"""
插件系统。
提供类似 GitHub Actions 的简单插件模型，插件用 Python 脚本编写。

插件目录结构::

    puglins/
      leave/
        __init__.py       插件入口（也可以叫 plugin.py）
        plugin.json       可选元数据

插件入口可以使用装饰器声明行为::

    from plugin import on_schedule

    @on_schedule('0 9 * * *')
    def run(ctx):
        ...
"""

from __future__ import annotations

import importlib.util
import json
import sys
import traceback
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable

from config import PROJECT_ROOT

__all__ = (
    'PluginContext',
    'PluginDefinition',
    'PluginManager',
    'plugin',
    'on_schedule',
    'on_start',
    'on_message',
    'on_event',
    'EVENT_START',
    'EVENT_MESSAGE',
    'PLUGIN_DIR'
)

PLUGIN_DIR = PROJECT_ROOT / 'puglins'

# 事件名。
EVENT_START = 'start'
EVENT_MESSAGE = 'message'


@dataclass
class PluginDefinition:
    """
    插件定义。
    """

    name: str
    directory: Path
    register: Callable[[PluginContext], Any] | None = None
    schedule: str | None = None
    job: Callable[[PluginContext], Any] | None = None
    handlers: dict[str, list[Callable[..., Any]]] = field(default_factory=dict)
    # 运行时通过 `ctx.on` 订阅的事件处理函数名，仅用于展示。
    runtime_handlers: dict[str, list[str]] = field(default_factory=dict)


@dataclass
class PluginContext:
    """
    插件运行时上下文。
    插件通过它访问工作流、数据库、配置、日志和事件总线。
    """

    name: str
    manager: 'PluginManager'
    wechat: Any = None
    db: Any = None

    # ------------------------------------------------------------ 事件

    def emit(self, event: str, **payload: Any) -> None:
        """
        触发插件事件。

        参数
        ----
        event : 事件名。
        payload : 事件数据。
        """

        self.manager.dispatch(event, **payload)

    def on(self, event: str, handler: Callable[..., Any]) -> None:
        """
        订阅插件事件。

        参数
        ----
        event : 事件名。
        handler : 处理函数，接收关键字参数。
        """

        self.manager.add_listener(event, handler)
        # 记录到插件定义，供 Web 面板展示。
        definition = self.manager.definitions.get(self.name)
        if definition is not None:
            names = definition.runtime_handlers.setdefault(event, [])
            handler_name = getattr(handler, '__name__', 'anonymous')
            if handler_name == '<lambda>':
                handler_name = 'lambda'
            if handler_name not in names:
                names.append(handler_name)

    # ------------------------------------------------------------ 微信

    def send_text(self, receive_id: str, text: str) -> None:
        """
        发送文本消息。

        参数
        ----
        receive_id : 接收人/群 ID。
        text : 文本内容。
        """

        self.wechat.send(self.wechat.SendTypeEnum.TEXT, receive_id=receive_id, text=text)

    def send_file(self, receive_id: str, file_path: str) -> None:
        """
        发送文件。

        参数
        ----
        receive_id : 接收人/群 ID。
        file_path : 本地文件路径。
        """

        self.wechat.send(self.wechat.SendTypeEnum.FILE, receive_id=receive_id, file_path=file_path)

    def send_image(self, receive_id: str, file_path: str) -> None:
        """
        发送图片。

        参数
        ----
        receive_id : 接收人/群 ID。
        file_path : 本地图片路径。
        """

        self.wechat.send(self.wechat.SendTypeEnum.IMAGE, receive_id=receive_id, file_path=file_path)

    def send_video(self, receive_id: str, file_path: str) -> None:
        """
        发送视频。

        参数
        ----
        receive_id : 接收人/群 ID。
        file_path : 本地视频路径。
        """

        self.wechat.send(self.wechat.SendTypeEnum.VIDEO, receive_id=receive_id, file_path=file_path)

    @property
    def account_id(self) -> str | None:
        """
        当前登录账号 ID。
        """

        if self.wechat is None:
            return None
        info = self.wechat.client.login_info or {}
        return info.get('id')

    @property
    def runnable(self) -> Callable[..., Any] | None:
        """
        插件的可执行入口函数。

        返回
        ----
        入口函数或 `None`。
        """

        definition = self.manager.definitions.get(self.name)
        return definition.register if definition else None

    @property
    def account_name(self) -> str | None:
        """
        当前登录账号昵称。
        """

        if self.wechat is None:
            return None
        info = self.wechat.client.login_info or {}
        return info.get('name')

    # ------------------------------------------------------------ 工具

    def log(self, message: str, **data: Any) -> None:
        """
        输出插件日志。

        参数
        ----
        message : 日志内容。
        data : 附加数据。
        """

        from logbus import log_bus

        suffix = ''.join(f' {key}={value!r}' for key, value in data.items())
        text = f'{message}{suffix}'
        log_bus.push(text, 'PLUGIN', source=self.name)
        # 直接写入底层 stdout，避免被日志总线重复收集。
        import sys

        stream = sys.stdout
        while hasattr(stream, 'original'):
            stream = stream.original
        try:
            stream.write(f'[plugin:{self.name}] {text}\n')
            stream.flush()
        except BaseException:  # noqa: BLE001
            pass

    def path(self, relative: str) -> Path:
        """
        获取插件目录下的文件路径。

        参数
        ----
        relative : 相对路径。

        返回
        ----
        绝对路径。
        """

        return self.manager.plugin_dir(self.name) / relative


class _Loader:
    """
    装饰器收集器。
    在插件模块加载期间记录 `plugin` / `on_*` 装饰器的声明。
    """

    def __init__(self) -> None:
        self._current: dict[str, Any] | None = None
        self._plugin_name: str | None = None

    def reset(self, plugin_name: str | None = None) -> None:
        self._current = {'register': None, 'schedule': None, 'handlers': {}, 'job': None}

    def finish(self) -> dict[str, Any]:
        current = self._current or {}
        self._current = None
        self._plugin_name = None
        return current

    def set_register(self, func: Callable, schedule: str | None = None) -> None:
        """
        记录插件入口函数（启动时执行一次）。
        """
        if self._current is None:
            self._current = {'register': None, 'schedule': None, 'handlers': {}, 'job': None}
        self._current['register'] = func
        if schedule and not self._current.get('schedule'):
            self._current['schedule'] = schedule

    def set_job(self, func: Callable, schedule: str) -> None:
        """
        记录定时任务函数（只在 cron 触发时执行，不在启动时执行）。
        """
        if self._current is None:
            self._current = {'register': None, 'schedule': None, 'handlers': {}, 'job': None}
        self._current['job'] = func
        self._current['schedule'] = schedule

    def add_handler(self, event: str, func: Callable) -> None:
        if self._current is None:
            self._current = {'register': None, 'schedule': None, 'handlers': {}}
        self._current['handlers'].setdefault(event, []).append(func)


loader = _Loader()


def plugin(
    schedule: str | None = None
) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """
    插件入口装饰器。
    被装饰的函数会在插件启动时调用，参数为 `PluginContext`。

    参数
    ----
    schedule : 可选 cron 表达式，格式：分 时 日 月 周。
    """

    def wrapper(func: Callable[..., Any]) -> Callable[..., Any]:
        loader.set_register(func, schedule)
        return func

    return wrapper


def on_schedule(
    schedule: str
) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """
    定时运行装饰器。
    被装饰的函数会按 cron 计划自动执行，参数为 `PluginContext`。

    参数
    ----
    schedule : cron 表达式，格式：分 时 日 月 周。
    """

    def wrapper(func: Callable[..., Any]) -> Callable[..., Any]:
        loader.set_job(func, schedule)
        return func

    return wrapper


def on_start() -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """
    插件启动事件装饰器。
    处理函数接收 `(ctx, **payload)`。
    """

    def wrapper(func: Callable[..., Any]) -> Callable[..., Any]:
        loader.add_handler(EVENT_START, func)
        return func

    return wrapper


def on_message() -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """
    收到微信消息事件装饰器。
    处理函数接收 `(ctx, message)`。
    """

    def wrapper(func: Callable[..., Any]) -> Callable[..., Any]:
        loader.add_handler(EVENT_MESSAGE, func)
        return func

    return wrapper


def on_event(event: str) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    """
    通用事件装饰器。

    参数
    ----
    event : 事件名。
    """

    def wrapper(func: Callable[..., Any]) -> Callable[..., Any]:
        loader.add_handler(event, func)
        return func

    return wrapper


def _wrap_handler(handler: Callable[..., Any], ctx: PluginContext) -> Callable[..., Any]:
    """
    包装事件处理函数，让装饰器声明的处理函数在触发时能拿到 `ctx`。

    参数
    ----
    handler : 处理函数。
    ctx : 插件上下文。
    """

    def wrapped(**payload: Any) -> Any:
        # 允许处理函数只接收 ctx，或接收 ctx 加上事件数据。
        try:
            return handler(ctx, **payload)
        except TypeError:
            return handler(ctx)

    return wrapped


class PluginManager:
    """
    插件管理器。
    负责发现、加载、调度和分发插件事件。
    """

    def __init__(
        self,
        wechat: Any = None,
        db: Any = None,
        plugins_dir: Path | None = None
    ) -> None:
        self.wechat = wechat
        self.db = db
        self.plugins_dir = Path(plugins_dir) if plugins_dir else PLUGIN_DIR
        self.definitions: dict[str, PluginDefinition] = {}
        self.contexts: dict[str, PluginContext] = {}
        self.listeners: dict[str, list[Callable[..., Any]]] = {}
        self.started = False
        self._scheduler = None
        self._activated: set[str] = set()

    # ------------------------------------------------------------ 基础

    def plugin_dir(self, name: str) -> Path:
        """
        获取插件目录。

        参数
        ----
        name : 插件名。
        """

        return self.plugins_dir / name

    def add_listener(self, event: str, handler: Callable[..., Any]) -> None:
        """
        订阅事件。

        参数
        ----
        event : 事件名。
        handler : 处理函数。
        """

        self.listeners.setdefault(event, []).append(handler)

    def dispatch(self, event: str, **payload: Any) -> None:
        """
        同步分发事件。

        参数
        ----
        event : 事件名。
        payload : 事件数据。
        """

        for handler in list(self.listeners.get(event, [])):
            try:
                handler(**payload)
            except BaseException as exc:  # noqa: BLE001
                print(f'[plugin] 事件 {event} 处理失败：{exc}', flush=True)
                traceback.print_exc()

    # ------------------------------------------------------------ 加载

    def discover(self) -> list[Path]:
        """
        发现插件入口。
        每个子目录包含 `__init__.py` 或 `plugin.py` 即为插件；
        目录名以 `_` 开头会被忽略。
        """

        if not self.plugins_dir.is_dir():
            return []

        result = []
        for item in sorted(self.plugins_dir.iterdir()):
            if not item.is_dir() or item.name.startswith('_'):
                continue
            if (item / 'plugin.py').is_file():
                result.append(item / 'plugin.py')
            elif (item / '__init__.py').is_file():
                result.append(item / '__init__.py')

        return result

    def load_all(self) -> None:
        """
        加载全部插件。
        """

        for entry in self.discover():
            try:
                self.load(entry)
            except BaseException as exc:  # noqa: BLE001
                print(f'[plugin] 加载失败 {entry}: {exc}', flush=True)
                traceback.print_exc()

    def load(self, entry: Path) -> PluginDefinition:
        """
        加载单个插件。

        参数
        ----
        entry : 插件入口文件。

        返回
        ----
        插件定义。
        """

        directory = entry.parent
        name = directory.name
        module_name = f'mirrorchat_plugin_{name}'
        spec = importlib.util.spec_from_file_location(module_name, entry)
        if spec is None or spec.loader is None:
            raise ImportError(f'无法加载插件：{entry}')
        module = importlib.util.module_from_spec(spec)
        sys.modules[module_name] = module

        loader.reset(name)
        try:
            spec.loader.exec_module(module)
        finally:
            collected = loader.finish()

        metadata = self._read_metadata(directory, module)
        definition = PluginDefinition(
            name=metadata.get('name') or name,
            directory=directory,
            register=collected.get('register') or metadata.get('register'),
            schedule=collected.get('schedule') or metadata.get('schedule'),
            job=collected.get('job')
        )
        for event, handlers in collected.get('handlers', {}).items():
            definition.handlers.setdefault(event, []).extend(handlers)

        self.definitions[name] = definition
        self.contexts[name] = PluginContext(
            name=name,
            manager=self,
            wechat=self.wechat,
            db=self.db
        )
        return definition

    def _read_metadata(self, directory: Path, module: Any) -> dict:
        """
        读取插件元数据。

        参数
        ----
        directory : 插件目录。
        module : 插件模块。
        """

        metadata: dict[str, Any] = {}
        file_path = directory / 'plugin.json'
        if file_path.is_file():
            try:
                data = json.loads(file_path.read_text(encoding='utf-8'))
                if isinstance(data, dict):
                    metadata.update(data)
            except BaseException:  # noqa: BLE001
                pass

        for key in ('name', 'schedule', 'register'):
            value = getattr(module, key, None)
            if value is not None:
                metadata.setdefault(key, value)

        return metadata

    # ------------------------------------------------------------ 启动

    def activate(self, name: str) -> None:
        """
        激活插件：调用入口函数并订阅事件。

        参数
        ----
        name : 插件目录名。
        """

        definition = self.definitions[name]
        ctx = self.contexts[name]
        if name in self._activated:
            return
        self._activated.add(name)

        if definition.register:
            definition.register(ctx)
        for event, handlers in definition.handlers.items():
            for handler in handlers:
                ctx.on(event, _wrap_handler(handler, ctx))
        ctx.log('已启动', schedule=definition.schedule or '手动')
        if definition.schedule:
            self._schedule(definition.schedule, name)

    def start(self) -> None:
        """
        启动全部插件（执行入口函数并触发 start 事件）。
        """

        if self.started:
            return
        self.started = True

        for name in self.definitions:
            ctx = self.contexts[name]
            try:
                self.activate(name)
            except BaseException as exc:  # noqa: BLE001
                ctx.log(f'启动失败：{exc}')
                traceback.print_exc()

        self.dispatch(EVENT_START)

    def stop(self) -> None:
        """
        停止全部插件。
        """

        self.started = False
        if self._scheduler is not None:
            try:
                self._scheduler.shutdown(wait=False)
            except BaseException:  # noqa: BLE001
                pass
            self._scheduler = None

    # ------------------------------------------------------------ 定时

    def _schedule(self, plan: str, plugin_name: str) -> None:
        """
        注册 cron 定时任务。

        参数
        ----
        plan : cron 表达式，格式：分 时 日 月 周。
        plugin_name : 插件名。
        """

        try:
            from apscheduler.schedulers.background import BackgroundScheduler
            from apscheduler.triggers.cron import CronTrigger
        except BaseException as exc:  # noqa: BLE001
            print(f'[plugin] 无法启用定时调度：{exc}', flush=True)
            return

        if self._scheduler is None:
            self._scheduler = BackgroundScheduler(timezone='Asia/Shanghai')
            self._scheduler.start()

        trigger = CronTrigger.from_crontab(plan, timezone='Asia/Shanghai')
        scheduler = self._scheduler
        manager = self

        def run() -> None:
            definition = manager.definitions[plugin_name]
            ctx = manager.contexts[plugin_name]
            job = definition.job or definition.register
            if not job:
                return
            try:
                ctx.log('定时触发')
                job(ctx)
            except BaseException as exc:  # noqa: BLE001
                ctx.log(f'定时任务失败：{exc}')
                traceback.print_exc()

        scheduler.add_job(
            run,
            trigger,
            id=f'plugin:{plugin_name}',
            name=plugin_name,
            replace_existing=True
        )
        print(f'[plugin:{plugin_name}] 已注册定时：{plan}', flush=True)

    # ------------------------------------------------------------ 执行

    def run_plugin(self, name: str) -> Any:
        """
        立即执行一次插件。
        定时任务使用的入口函数（`@on_schedule` 声明的函数）。
        如果事件处理器也是入口函数，这里只执行入口。

        参数
        ----
        name : 插件名。
        """

        definition = self.definitions.get(name)
        if definition is None:
            raise KeyError(f'插件不存在：{name}')
        ctx = self.contexts[name]
        # 还没激活的话先激活（不重复触发）。
        self.activate(name)
        job = definition.job or definition.register
        if not job:
            raise RuntimeError(f'插件没有可执行的入口：{name}')
        ctx.log('手动执行')
        return job(ctx)

    def list_plugins(self) -> list[dict]:
        """
        列出全部插件（含注册功能信息）。
        """

        result = []
        for name, definition in self.definitions.items():
            handlers = {
                event: [getattr(handler, '__name__', str(handler)) for handler in items]
                for event, items in definition.handlers.items()
            }
            # 合并运行时通过 `ctx.on` 订阅的处理函数。
            for event, names in definition.runtime_handlers.items():
                bucket = handlers.setdefault(event, [])
                for handler_name in names:
                    if handler_name not in bucket:
                        bucket.append(handler_name)
            # 入口函数。
            entry = definition.register
            job = definition.job
            description = ((job or entry).__doc__ or '').strip().split('\n')[0] if (job or entry) else ''
            result.append({
                'name': name,
                'schedule': definition.schedule,
                'directory': str(definition.directory),
                'activated': name in self._activated,
                'entry': getattr(entry, '__name__', None) if entry else None,
                'job': getattr(job, '__name__', None) if job else None,
                'handlers': handlers,
                'description': description
            })
        return result

    def plugin_info(self, name: str) -> dict | None:
        """
        单个插件详情。

        参数
        ----
        name : 插件名。
        """

        for item in self.list_plugins():
            if item['name'] == name:
                return item
        return None
