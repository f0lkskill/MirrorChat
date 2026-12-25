#!/usr/bin/env python3

"""
Leave 插件：生成请假条视频并发送给指定接收人。

用法：

- 定时：每周的周日到周四 17:00 自动执行（`@on_schedule`）
- 手动：发送 `leave` 消息触发（`on_message` 事件）
"""

from datetime import datetime, time, timedelta
from json import loads
from pathlib import Path
from random import randint, uniform
from time import sleep
from uuid import uuid4

from httpx import Client

from config import PROJECT_ROOT, settings
from plugin import PluginContext, on_schedule

__all__ = (
    'run',
    'scheduled',
    'register',
    'handle',
    'send_video',
    'build_leave_payload',
    'random_apply_times'
)

LLL_BASE_URL = settings.leave_base_url or 'https://LazyLeaveLite.pythonanywhere.com'
PROFILE_FILE = PROJECT_ROOT / '.local' / 'profile.json'
VIDEO_DIR = PROJECT_ROOT / 'cache' / 'plugins' / 'leave'
# 视频生成后随机等待时长范围（秒）：0~5 分钟。
WAIT_MIN_SECONDS = 0
WAIT_MAX_SECONDS = 300
# 自动运行时间：周日到周四 17:00（周五、周六不运行）。
SCHEDULE_HOUR = 17
SCHEDULE_DAYS = 'sun,mon,tue,wed,thu'
SCHEDULE_MINUTE = 0
# 视频固定发送给该接收人。
RECEIVE_ID = 'wxid_9h6aez7yf7k322'
# 合理的申请时间段起始时间（当天 08:00），审批间隔 3~60 分钟，精确到秒随机。
DAY_START_HOUR = 8
APPROVE_GAP_MIN_SECONDS = 3 * 60
APPROVE_GAP_MAX_SECONDS = 60 * 60
TIME_FORMAT = '%Y-%m-%d %H:%M:%S'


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


def _today_value(value: object, date_text: str) -> str:
    """
    把时间字段的日期部分替换为指定日期，保留原时间部分。

    参数
    ----
    value : 原始时间文本。
    date_text : 目标日期（YYYY-MM-DD）。

    返回
    ----
    替换日期后的时间文本。
    """

    text = str(value or '').strip()
    if not text:
        return text
    for fmt in ('%Y-%m-%d %H:%M:%S', '%Y-%m-%d %H:%M', '%H:%M:%S', '%H:%M'):
        try:
            parsed = datetime.strptime(text, fmt)
            return f'{date_text} {parsed.strftime("%H:%M:%S")}'
        except ValueError:
            continue
    return text


def random_apply_times(now: datetime | None = None) -> tuple[str, str]:
    """
    随机生成当天合理的申请时间与审批时间。
    两个时间均不超过自动运行时间（当天 17:00），也不超过当前时间；
    时、分、秒全部随机。

    参数
    ----
    now : 当前时间，默认取系统时间。

    返回
    ----
    (applyTime, approveTime)，格式为 `YYYY-MM-DD HH:MM:SS`。
    """

    current = now or datetime.now()
    today = current.date()
    run_at = datetime.combine(today, time(SCHEDULE_HOUR, SCHEDULE_MINUTE))
    cap = min(current, run_at).replace(microsecond=0)
    window_start = datetime.combine(today, time(DAY_START_HOUR, 0))
    # 凌晨手动触发时，回退到当天 00:00 作为起始时间。
    if cap < window_start:
        window_start = datetime.combine(today, time(0, 0))

    total = max(0, int((cap - window_start).total_seconds()))
    apply_offset = randint(0, max(0, total - APPROVE_GAP_MIN_SECONDS))
    remaining = max(0, total - apply_offset)
    gap = randint(
        min(APPROVE_GAP_MIN_SECONDS, remaining),
        min(APPROVE_GAP_MAX_SECONDS, remaining)
    )
    approve_offset = min(total, apply_offset + gap)

    apply_time = window_start + timedelta(seconds=apply_offset)
    approve_time = window_start + timedelta(seconds=approve_offset)
    return apply_time.strftime(TIME_FORMAT), approve_time.strftime(TIME_FORMAT)


def build_leave_payload(now: datetime | None = None) -> dict:
    """
    基于 `.local\\profile.json` 生成当天请假数据。
    `startTime`/`endTime` 使用当天日期，`applyTime`/`approveTime` 随机生成且不超过运行时间。

    参数
    ----
    now : 当前时间，默认取系统时间。

    返回
    ----
    可直接提交给 LazyLeaveLite 的数据。
    """

    current = now or datetime.now()
    data = load_profile()
    date_text = current.strftime('%Y-%m-%d')
    data['startTime'] = _today_value(data.get('startTime'), date_text)
    data['endTime'] = _today_value(data.get('endTime'), date_text)
    data['applyTime'], data['approveTime'] = random_apply_times(current)
    return data


def generate_video(payload: dict | None = None) -> Path:
    """
    请求 LazyLeaveLite 生成请假条视频并下载到本地。

    参数
    ----
    payload : 请假数据，默认自动生成当天数据。

    返回
    ----
    本地视频路径。
    """

    if payload is None:
        payload = build_leave_payload()

    with Client(headers=build_headers(), follow_redirects=True, timeout=150.0) as client:
        response = client.post(f'{LLL_BASE_URL}/api/video/generate', json=payload)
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
    把视频作为消息入队发送给固定接收人 `wxid_9h6aez7yf7k322`。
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

    send_id = enqueue_message(ctx.db, RECEIVE_ID, 'video', file_path=str(file_path))
    ctx.log('视频已加入发送队列', receive_id=RECEIVE_ID, send_id=send_id)
    return send_id


def run(ctx: PluginContext) -> int:
    """
    申请请假条视频，拿到视频后随机等待 0~5 分钟，再发送给固定接收人。

    参数
    ----
    ctx : 插件上下文。

    返回
    ----
    发送 ID。
    """

    ctx.log('开始申请请假条视频', url=LLL_BASE_URL)
    payload = build_leave_payload()
    ctx.log(
        '已生成当天请假数据',
        start=payload.get('startTime'),
        end=payload.get('endTime'),
        apply=payload.get('applyTime'),
        approve=payload.get('approveTime')
    )
    file_path = generate_video(payload)
    delay = uniform(WAIT_MIN_SECONDS, WAIT_MAX_SECONDS)
    ctx.log('视频已生成，随机等待后发送', path=str(file_path), wait=round(delay, 1))
    sleep(delay)
    ctx.log('等待结束，开始发送给指定接收人', receive_id=RECEIVE_ID, wait=round(delay, 1))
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


@on_schedule(f'0 {SCHEDULE_HOUR} * * {SCHEDULE_DAYS}')
def scheduled(ctx: PluginContext) -> int:
    """
    每周的周日到周四 17:00 自动生成并发送请假条视频（周五、周六不运行）。
    也可以设置 `MC_PLUGIN_AUTORUN=leave` 在启动后立即运行一次。
    """

    return run(ctx)
