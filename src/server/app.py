#!/usr/bin/env python3

"""
Web 管理服务。
使用 Bottle 提供页面、静态资源和管理 API。
"""

import socket
from datetime import date, datetime
from json import dumps, loads
from os import walk
from pathlib import Path

from bottle import Bottle, HTTPResponse, request, run, static_file
from reydb import Database

from avatar import avatar_map, ensure_avatar_table, get_avatar
from config import PROJECT_ROOT, settings # type: ignore
from database import build_database
from mapping import (
    add_mapping,
    delete_mapping,
    ensure_mapping_table,
    get_mapping,
    list_mappings,
    update_mapping
)
from sender import enqueue_message
from wechat_xml import parse_wechat_xml
from logbus import log_bus, LEVEL_COLORS

__all__ = ('app', 'get_db', 'set_wechat', 'set_plugins', 'main')

SERVER_ROOT = Path(__file__).resolve().parent
STATIC_ROOT = SERVER_ROOT / 'static'
VIEWS_ROOT = SERVER_ROOT / 'views'
RUNTIME_FILE = PROJECT_ROOT / '.local' / 'runtime.json'
UPLOAD_ROOT = PROJECT_ROOT / 'cache' / 'upload'
MEDIA_ROOT = PROJECT_ROOT / 'cache' / 'media'

app = Bottle()
_db: Database | None = None
_wechat = None
_plugins = None


def set_plugins(plugins) -> None:
    """
    保存插件管理器实例，供 Web 管理台使用。

    参数
    ----
    plugins : `PluginManager` 实例。
    """

    global _plugins
    _plugins = plugins


def set_wechat(wechat) -> None:
    """
    保存工作流中的 `WeChat` 实例，供媒体下载使用。

    参数
    ----
    wechat : `WeChat` 实例。
    """

    global _wechat
    _wechat = wechat


def get_db() -> Database:
    """
    获取数据库单例，并确保映射表存在。

    返回
    ----
    `Database` 实例。
    """

    global _db

    if _db is None:
        _db = build_database()
        ensure_mapping_table(_db)
        ensure_avatar_table(_db)

    return _db


def json_default(value):
    """
    JSON 序列化补充处理。

    参数
    ----
    value : 无法直接序列化的值。

    返回
    ----
    可序列化的值。
    """

    if isinstance(value, (datetime, date)):
        return value.isoformat(sep=' ')

    return str(value)


def json_response(data, status: int = 200) -> HTTPResponse:
    """
    构建 JSON 响应。

    参数
    ----
    data : 响应数据。
    status : HTTP 状态码。

    返回
    ----
    `HTTPResponse` 实例。
    """

    body = dumps(data, ensure_ascii=False, default=json_default)
    response = HTTPResponse(
        body=body,
        status=status,
        content_type='application/json; charset=utf-8'
    )

    return response


def api_error(text: str, status: int = 400) -> HTTPResponse:
    """
    构建错误响应。

    参数
    ----
    text : 错误说明。
    status : HTTP 状态码。

    返回
    ----
    `HTTPResponse` 实例。
    """

    return json_response({'ok': False, 'error': text}, status)


def is_port_open(port: int, host: str = '127.0.0.1') -> bool:
    """
    检测端口是否在监听。

    参数
    ----
    port : 端口。
    host : 主机。

    返回
    ----
    是否监听。
    """

    with socket.socket() as sock:
        sock.settimeout(0.3)
        result = sock.connect_ex((host, port)) == 0

    return result


def read_runtime_info() -> dict:
    """
    读取工作流写入的运行时信息。

    返回
    ----
    运行时信息。
    """

    if not RUNTIME_FILE.is_file():
        return {}

    try:
        return loads(RUNTIME_FILE.read_text(encoding='utf-8'))
    except BaseException:  # noqa: BLE001
        return {}


@app.get('/')
def index():
    """
    首页。
    """

    return static_file('index.html', root=VIEWS_ROOT)


@app.get('/static/<path:path>')
def static(path: str):
    """
    静态资源。
    """

    return static_file(path, root=STATIC_ROOT)


@app.get('/api/avatar/<contact_id>')
def api_avatar(contact_id: str):
    """
    联系人头像文件。
    """

    try:
        item = get_avatar(get_db(), contact_id)
    except BaseException:  # noqa: BLE001
        return HTTPResponse(status=404)
    if not item:
        return HTTPResponse(status=404)
    path = Path(item['file_path'])
    if not path.is_file():
        return HTTPResponse(status=404)

    return static_file(path.name, root=str(path.parent))


@app.get('/api/media/<message_id:int>')
def api_media(message_id: int):
    """
    下载并返回消息中的图片或视频。
    """

    if _wechat is None:
        return HTTPResponse(status=404, body='工作流未运行')

    try:
        db = get_db()
        table = db.wechat.execute.select(
            'message_receive',
            where='"message_id" = :message_id',
            message_id=message_id
        ).to_table()
        if not table:
            return HTTPResponse(status=404, body='消息不存在')

        parsed = parse_wechat_xml(str(table[0].get('data') or '')) or {}
        media = parsed.get('media') or {}
        cdn_id = media.get('cdn_id')
        aes_key = media.get('aes_key') or ''
        media_type = media.get('type')
        ext = media.get('ext') or 'bin'
        if not cdn_id or media_type not in ('video', 'big_image', 'medium_image', 'thumb_image'):
            return HTTPResponse(status=400, body='该消息不包含可下载的媒体')

        # 缓存。
        MEDIA_ROOT.mkdir(parents=True, exist_ok=True)
        file_path = MEDIA_ROOT / f'{message_id}.{ext}'
        if not file_path.is_file():
            _wechat.client.download_media(media_type, cdn_id, aes_key, str(file_path))

        if not file_path.is_file():
            return HTTPResponse(status=500, body='媒体下载失败')

        return static_file(file_path.name, root=str(file_path.parent))
    except BaseException as exc:  # noqa: BLE001
        return HTTPResponse(status=500, body=f'媒体下载失败：{exc}')


@app.get('/api/file/<message_id:int>')
def api_file(message_id: int):
    """
    返回接收文件消息对应的本地文件。
    """

    try:
        db = get_db()
        table = db.wechat.execute.select(
            'message_receive',
            where='"message_id" = :message_id',
            message_id=message_id
        ).to_table()
        if not table:
            return HTTPResponse(status=404, body='消息不存在')

        parsed = parse_wechat_xml(str(table[0].get('data') or '')) or {}
        name = parsed.get('title')
        file_dir = (read_runtime_info().get('login_info') or {}).get('file_dir')
        if not name or not file_dir or not Path(file_dir).is_dir():
            return HTTPResponse(status=404, body='文件目录不可用')

        # 在微信文件目录中查找同名文件。
        for dir_path, _, file_names in walk(file_dir):
            if name in file_names:
                file_path = Path(dir_path) / name
                return static_file(file_path.name, root=str(file_path.parent), download=True)

        return HTTPResponse(status=404, body='文件未找到')
    except BaseException as exc:  # noqa: BLE001
        return HTTPResponse(status=500, body=f'文件读取失败：{exc}')


@app.get('/api/send_file/<send_id:int>')
def api_send_file(send_id: int):
    """
    返回已发送文件消息对应的本地文件。
    """

    try:
        db = get_db()
        table = db.wechat.execute.select(
            'message_send',
            where='"send_id" = :send_id',
            send_id=send_id
        ).to_table()
        if not table:
            return HTTPResponse(status=404, body='记录不存在')

        file_path = (table[0].get('parameter') or {}).get('file_path')
        if not file_path:
            return HTTPResponse(status=404, body='该消息没有文件')
        path = Path(file_path)
        if not path.is_file():
            return HTTPResponse(status=404, body='文件不存在')

        if table[0].get('type') in ('image', 'video'):
            return static_file(path.name, root=str(path.parent))
        return static_file(path.name, root=str(path.parent), download=True)
    except BaseException as exc:  # noqa: BLE001
        return HTTPResponse(status=500, body=f'文件读取失败：{exc}')


@app.get('/api/status')
def api_status():
    """
    服务状态：数据库、端口、登录信息和统计数据。
    """

    data = {
        'ok': True,
        'time': datetime.now().isoformat(sep=' ', timespec='seconds'),
        'runtime': read_runtime_info(),
        'ports': {
            'hook': is_port_open(settings.send_port),
            'workflow': is_port_open(settings.receive_port),
            'web': True,
            'hook_port': settings.send_port,
            'workflow_port': settings.receive_port,
            'web_port': settings.web_port
        }
    }

    # 数据库。
    try:
        db = get_db()
        version = db.wechat.execute('SELECT version()').scalar()
        stats = db.wechat.execute.select('stats_wechat').to_table()
        data['database'] = {'ok': True, 'version': version, 'stats': stats}

        # 当前账号头像。
        avatars = avatar_map(db)
        login = data['runtime'].get('login_info') or {}
        login['avatar'] = bool(login.get('id') and login['id'] in avatars)
    except BaseException as exc:  # noqa: BLE001
        data['database'] = {'ok': False, 'error': str(exc)}

    return json_response(data)


@app.get('/api/contacts')
def api_contacts():
    """
    联系人/群列表，支持搜索。
    """

    search = request.query.get('search', '').strip()
    limit = min(int(request.query.get('limit', '50')), 200)

    try:
        db = get_db()
        user_where = 'TRUE'
        room_where = 'TRUE'
        query = {}
        if search:
            user_where = '("name" ILIKE :search OR "user_id" ILIKE :search)'
            room_where = '("name" ILIKE :search OR "room_id" ILIKE :search)'
            query = {'search': f'%{search}%'}
        users = db.wechat.execute.select(
            'contact_user',
            ['user_id', 'name', 'is_contact', 'update_time'],
            user_where,
            order='"update_time" DESC NULLS LAST',
            limit=limit,
            **query
        ).to_table()
        rooms = db.wechat.execute.select(
            'contact_room',
            ['room_id', 'name', 'is_contact', 'update_time'],
            room_where,
            order='"update_time" DESC NULLS LAST',
            limit=limit,
            **query
        ).to_table()
        for item in users:
            item['id'] = item.pop('user_id')
        for item in rooms:
            item['id'] = item.pop('room_id')
        avatars = avatar_map(db)
        for item in users + rooms:
            item['avatar'] = item['id'] in avatars
    except BaseException as exc:  # noqa: BLE001
        return api_error(str(exc), 500)

    return json_response({'ok': True, 'users': users, 'rooms': rooms})


@app.get('/api/messages')
def api_messages():
    """
    最近收到的消息。
    """

    limit = min(int(request.query.get('limit', '50')), 200)

    try:
        db = get_db()
        table = db.wechat.execute.select(
            'message_receive',
            order='"message_time" DESC',
            limit=limit
        ).to_table()
        for item in table:
            item['message_id'] = str(item['message_id'])
            item['parsed'] = parse_wechat_xml(str(item.get('data') or ''))
    except BaseException as exc:  # noqa: BLE001
        return api_error(str(exc), 500)

    return json_response({'ok': True, 'messages': table})


@app.get('/api/sends')
def api_sends():
    """
    最近发送的消息。
    """

    limit = min(int(request.query.get('limit', '50')), 200)

    try:
        db = get_db()
        table = db.wechat.execute.select(
            'message_send',
            order='"send_id" DESC',
            limit=limit
        ).to_table()
    except BaseException as exc:  # noqa: BLE001
        return api_error(str(exc), 500)

    return json_response({'ok': True, 'sends': table})


@app.get('/api/mappings')
def api_mappings_get():
    """
    映射列表。
    """

    try:
        table = list_mappings(get_db())
    except BaseException as exc:  # noqa: BLE001
        return api_error(str(exc), 500)

    return json_response({'ok': True, 'mappings': table})


@app.post('/api/mappings')
def api_mappings_post():
    """
    新增映射。
    """

    data = request.json or {}
    name = str(data.get('name', '')).strip()
    receive_id = str(data.get('receive_id', '')).strip()
    note = data.get('note') or None
    if not name or not receive_id:
        return api_error('name 和 receive_id 不能为空')

    try:
        mapping_id = add_mapping(get_db(), name, receive_id, note)
    except BaseException as exc:  # noqa: BLE001
        return api_error(str(exc), 500)

    return json_response({'ok': True, 'id': mapping_id})


@app.put('/api/mappings/<mapping_id:int>')
def api_mappings_put(mapping_id: int):
    """
    修改映射。
    """

    data = request.json or {}
    name = str(data.get('name', '')).strip()
    receive_id = str(data.get('receive_id', '')).strip()
    note = data.get('note') or None
    if not name or not receive_id:
        return api_error('name 和 receive_id 不能为空')

    try:
        db = get_db()
        if get_mapping(db, mapping_id) is None:
            return api_error('映射不存在', 404)
        update_mapping(db, mapping_id, name, receive_id, note)
    except BaseException as exc:  # noqa: BLE001
        return api_error(str(exc), 500)

    return json_response({'ok': True})


@app.delete('/api/mappings/<mapping_id:int>')
def api_mappings_delete(mapping_id: int):
    """
    删除映射。
    """

    try:
        delete_mapping(get_db(), mapping_id)
    except BaseException as exc:  # noqa: BLE001
        return api_error(str(exc), 500)

    return json_response({'ok': True})


@app.post('/api/upload')
def api_upload():
    """
    上传文件或图片，保存到本地缓存目录。
    返回本地路径，供发送队列直接使用。
    """

    upload = request.files.get('file')
    if upload is None:
        return api_error('缺少文件')

    # 保存。
    name = Path(upload.filename or 'file').name
    dir_path = UPLOAD_ROOT / datetime.now().strftime('%Y%m%d')
    dir_path.mkdir(parents=True, exist_ok=True)
    file_path = dir_path / f'{datetime.now():%H%M%S}_{name}'
    upload.save(str(file_path), overwrite=True)

    return json_response({
        'ok': True,
        'path': str(file_path),
        'name': name,
        'size': file_path.stat().st_size,
        'mime': upload.content_type or ''
    })


@app.post('/api/send')
def api_send():
    """
    消息入队。
    参数：`receive_id` 或 `mapping`，`type`，`text` 或 `file_path`。
    """

    data = request.json or {}
    receive_id = str(data.get('receive_id', '')).strip()
    mapping_name = str(data.get('mapping', '')).strip()
    send_type = data.get('type', 'text')
    text = data.get('text')
    file_path = data.get('file_path')

    if send_type not in ('text', 'file', 'image', 'video'):
        return api_error('type 必须是 text、file、image 或 video')

    try:
        db = get_db()

        # 通过映射解析接收人。
        if not receive_id and mapping_name:
            mappings = list_mappings(db)
            for item in mappings:
                if item['name'] == mapping_name:
                    receive_id = item['receive_id']
                    break
            else:
                return api_error('映射不存在', 404)

        if not receive_id:
            return api_error('receive_id 或 mapping 不能为空')

        # 入队。
        send_id = enqueue_message(db, receive_id, send_type, text, file_path)
    except BaseException as exc:  # noqa: BLE001
        return api_error(str(exc), 500)

    return json_response({'ok': True, 'send_id': send_id, 'receive_id': receive_id})


@app.get('/api/plugins')
def api_plugins():
    """
    插件列表。
    """

    if _plugins is None:
        return json_response({'ok': True, 'plugins': []})

    try:
        return json_response({'ok': True, 'plugins': _plugins.list_plugins()})
    except BaseException as exc:  # noqa: BLE001
        return api_error(str(exc), 500)


@app.post('/api/plugins/<name>/run')
def api_plugin_run(name: str):
    """
    手动运行插件。

    参数
    ----
    name : 插件名。
    """

    if _plugins is None:
        return api_error('插件系统未启动', 503)

    from threading import Thread

    def run_plugin() -> None:
        """
        后台执行插件。
        """

        try:
            _plugins.run_plugin(name)
        except BaseException as exc:  # noqa: BLE001
            log_bus.push(f'插件 {name} 运行失败：{exc}', 'ERROR', source=name)

    Thread(target=run_plugin, daemon=True).start()
    log_bus.push(f'手动触发插件 {name}', 'SYSTEM', source='web')
    return json_response({'ok': True, 'name': name})


@app.get('/api/logs')
def api_logs():
    """
    全局日志（增量）。
    """

    try:
        after = int(request.query.get('after', '0'))
        limit = min(int(request.query.get('limit', '200')), 500)
        level = request.query.get('level') or None
        return json_response({
            'ok': True,
            'logs': log_bus.query(after=after, limit=limit, level=level),
            'colors': LEVEL_COLORS
        })
    except BaseException as exc:  # noqa: BLE001
        return api_error(str(exc), 500)


@app.delete('/api/logs')
def api_logs_clear():
    """
    清空日志。
    """

    log_bus.clear()
    return json_response({'ok': True})


def main() -> None:
    """
    启动 Web 管理服务。
    """

    # 初始化。
    get_db()

    # 启动。
    print(f"启动 Web 管理服务：http://{settings.web_host}:{settings.web_port}")
    run(
        app,
        host=settings.web_host,
        port=settings.web_port,
        debug=False,
        quiet=False
    )


if __name__ == '__main__':
    main()
