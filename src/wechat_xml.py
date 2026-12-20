#!/usr/bin/env python3

"""
微信 XML 消息解析。
把撤回、文件、链接、视频等 XML 消息转换成前端可直接展示的结构。
"""

from pathlib import Path
from xml.etree import ElementTree

__all__ = ('parse_wechat_xml',)


def format_size(size: int | None) -> str:
    """
    格式化文件大小。

    参数
    ----
    size : 字节数。

    返回
    ----
    可读文本。
    """

    if not size:
        return ''
    units = ('B', 'KB', 'MB', 'GB')
    value = float(size)
    for unit in units:
        if value < 1024 or unit == units[-1]:
            return f'{value:.0f} {unit}' if unit == 'B' else f'{value:.1f} {unit}'
        value /= 1024

    return f'{size} B'


def text_of(node: ElementTree.Element | None, path: str, default: str = '') -> str:
    """
    读取子节点文本。

    参数
    ----
    node : 节点。
    path : 子节点路径。
    default : 默认值。

    返回
    ----
    文本。
    """

    if node is None:
        return default
    value = node.findtext(path)

    return (value or default).strip()


def parse_wechat_xml(text: str) -> dict | None:
    """
    解析微信 XML 消息。

    参数
    ----
    text : 原始消息内容。

    返回
    ----
    解析结果，非 XML 时返回 `None`。
    """

    text = (text or '').strip()
    if not text.startswith('<'):
        return None

    # 解析。
    try:
        root = ElementTree.fromstring(text)
    except ElementTree.ParseError:
        return {'kind': 'xml', 'title': '无法解析的 XML'}

    # 系统消息。
    if root.tag == 'sysmsg':
        sys_type = root.get('type') or 'system'
        replace = text_of(root, './/replacemsg')
        if sys_type == 'revokemsg':
            return {'kind': 'revoke', 'title': replace or '消息已撤回'}
        if sys_type == 'pat':
            return {'kind': 'system', 'title': replace or '拍了拍'}
        return {'kind': 'system', 'title': replace or f'系统消息（{sys_type}）'}

    # 普通消息。
    if root.tag == 'msg':

        # 应用消息。
        appmsg = root.find('appmsg')
        if appmsg is not None:
            app_type = int(text_of(appmsg, 'type', '0') or 0)
            title = text_of(appmsg, 'title')
            desc = text_of(appmsg, 'des')
            url = text_of(appmsg, 'url')
            appattach = appmsg.find('appattach')
            filename = text_of(appattach, 'filename')
            fileext = text_of(appattach, 'fileext')
            size_text = text_of(appattach, 'totallen')
            size = int(size_text) if size_text.isdigit() else None

            # 文件。
            if filename or app_type in (6, 8, 74):
                name = title or filename
                detail = ' · '.join(
                    item for item in (fileext.upper(), format_size(size)) if item
                )
                return {
                    'kind': 'file',
                    'title': name,
                    'desc': detail,
                    'media': {
                        'type': 'file',
                        'cdn_id': text_of(appattach, 'cdnattachurl'),
                        'aes_key': text_of(appattach, 'aeskey'),
                        'ext': fileext or Path(name).suffix.lstrip('.'),
                        'size': size
                    }
                }

            # 引用。
            if app_type == 57:
                return {'kind': 'quote', 'title': title or '引用消息', 'desc': desc}

            # 链接。
            if url:
                return {'kind': 'link', 'title': title or url, 'desc': desc, 'url': url}

            # 其它应用消息。
            return {'kind': 'app', 'title': title or '应用消息', 'desc': desc, 'url': url}

        # 视频。
        video = root.find('videomsg')
        if video is not None:
            length = video.get('playlength') or ''
            size = video.get('length') or ''
            detail = ' · '.join(
                item for item in (
                    f'{length} 秒' if length else '',
                    format_size(int(size)) if size.isdigit() else ''
                ) if item
            )
            return {
                'kind': 'video',
                'title': '视频',
                'desc': detail,
                'duration': int(length) if length.isdigit() else None,
                'media': {
                    'type': 'video',
                    'cdn_id': video.get('cdnvideourl') or '',
                    'aes_key': video.get('aeskey') or '',
                    'ext': 'mp4'
                }
            }

        # 图片。
        img = root.find('img')
        if img is not None:
            return {
                'kind': 'image',
                'title': '图片',
                'media': {
                    'type': 'big_image',
                    'cdn_id': img.get('cdnbigimgurl') or img.get('cdnmidimgurl') or '',
                    'aes_key': img.get('aeskey') or '',
                    'ext': 'jpg'
                }
            }

        # 表情。
        if root.find('emoji') is not None:
            return {'kind': 'emoji', 'title': '表情'}

        # 位置。
        if root.find('location') is not None:
            return {'kind': 'location', 'title': '位置'}

    # 其它 XML。
    return {'kind': 'xml', 'title': f'XML 消息（{root.tag}）'}
