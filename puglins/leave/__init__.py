#!/usr/bin/env python3

"""
Leave 插件：生成请假条视频并发送给当前账号。

用法：

- 定时：每个工作日（周一至周五）17:00 自动执行（`@on_schedule`）
- 手动：发送 `leave` 消息给当前账号（`on_message` 事件）
"""

from json import loads
from pathlib import Path
from random import uniform
from time import sleep
from uuid import uuid4

from httpx import Client

from config import PROJECT_ROOT, settings
from plugin import PluginContext, on_schedule

__all__ = ('run', 'scheduled', 'register', 'handle', 'send_video')

LLL_BASE_URL = settings.leave_base_url or 'https://LazyLeaveLite.pythonanywhere.com'
PROFILE_FILE = PROJECT_ROOT / '.local' / 'profile.json'
VIDEO_DIR = PROJECT_ROOT / 'cache' / 'plugins' / 'leave'
# 视频生成后随机等待时长范围（秒）：0~5 分钟。
WAIT_MIN_SECONDS = 0
WAIT_MAX_SECONDS = 300


def load_profile() -> dict:
    """
    读取 `.local\\profile.json`。

    返回
    ----
    请假条字段。
    """

    return loads(PROFILE_FILE.read_text(encoding='utf-8-sig'))


def build_headers() -> dict[str, str]:
    """
    构建请求头。
    从 `.local\\profile.json` 读取额外请求头（`headers` 字段），
    并带上兑换码 Cookie（`code` 字段）。

    返回
    ----
    请求头。
    """

    headers: dict[str, str] = {}
    try:
        data = load_profile()
    except BaseException:
        data = {}

    extra = data.get('headers')
    if isinstance(extra, dict):
        headers.update({str(k): str(v) for k, v in extra.items()})

    code = data.get('code') or data.get('redeem_code')
    if code:
        cookie = headers.get('Cookie') or headers.get('cookie') or ''
        prefix = f'{cookie}; ' if cookie else ''
        headers['Cookie'] = f'{prefix}lll_redeem={code}'

    return headers


def generate_video() -> Path:
    """
    请求 LazyLeaveLite 生成请假条视频并下载到本地。

    返回
    ----
    本地视频路径。
    """

    with Client(headers=build_headers(), follow_redirects=True, timeout=150.0) as client:
        response = client.post(f'{LLL_BASE_URL}/api/video/generate', json=load_profile())
        data = response.json()
        if not response.is_success or not data.get('ok'):
            raise RuntimeError(f"生成视频失败：{data.get('message') or response.status_code}")

        download_url = data.get('download_url') or ''
        ext = data.get('ext') or 'mp4'
        VIDEO_DIR.mkdir(parents=True, exist_ok=True)
        file_path = VIDEO_DIR / f'{uuid4().hex}.{ext}'
        video = client.get(download_url)
        if not video.is_success:
            raise RuntimeError(f'下载视频失败：{video.status_code}')
        file_path.write_bytes(video.content)

        return file_path


def send_video(ctx: PluginContext, file_path: Path) -> int:
    """
    把视频作为消息入队发送给当前账号。
    绕过 reywechat 的文件服务上传（reyserver 可能未运行），
    直接写入 `message_send` 表，由发送队列读取本地文件发送。

    参数
    ----
    ctx : 插件上下文。
    file_path : 视频文件路径。

    返回
    ----
    发送 ID。
    """

    from sender import enqueue_message

    account_id = ctx.account_id
    if not account_id:
        raise RuntimeError('当前账号未登录，无法发送请假条视频')
    send_id = enqueue_message(ctx.db, account_id, 'video', file_path=str(file_path))
    ctx.log('视频已加入发送队列', send_id=send_id)
    return send_id


def run(ctx: PluginContext) -> int:
    """
    申请请假条视频，拿到视频后随机等待 0~5 分钟，再发送给自己。

    参数
    ----
    ctx : 插件上下文。

    返回
    ----
    发送 ID。
    """

    ctx.log('开始申请请假条视频', url=LLL_BASE_URL)
    file_path = generate_video()
    delay = uniform(WAIT_MIN_SECONDS, WAIT_MAX_SECONDS)
    ctx.log('视频已生成，随机等待后发送', path=str(file_path), wait=round(delay, 1))
    sleep(delay)
    ctx.log('等待结束，开始发送给自己', wait=round(delay, 1))
    return send_video(ctx, file_path)


def handle(ctx: PluginContext, message) -> None:
    """
    消息事件处理：收到 `leave` 消息时触发一次生成并发送。

    参数
    ----
    ctx : 插件上下文。
    message : `WeChatMessage` 实例。
    """

    text = (getattr(message, 'text', '') or '').strip().lower()
    if text != 'leave':
        return
    ctx.log('收到 leave 消息')
    run(ctx)


def register(ctx: PluginContext) -> None:
    """
    注册插件：订阅消息事件。
    """

    ctx.on('message', lambda **payload: handle(ctx, payload.get('message')))


@on_schedule('0 17 * * 1-5')
def scheduled(ctx: PluginContext) -> int:
    """
    每个工作日（周一至周五）17:00 自动生成并发送请假条视频。
    也可以设置 `MC_PLUGIN_AUTORUN=leave` 在启动后立即运行一次。
    """

    return run(ctx)
