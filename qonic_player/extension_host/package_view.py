"""Bounded text and passive icons for local package confirmation and management."""
from __future__ import annotations

from base64 import b64encode
import re
from struct import unpack_from
import zlib

from qonic_extension_api._package import MAX_ICON
from qonic_extension_api._publisher import ALGORITHM

_ADAPTER_LABELS = {
    "managed.stream": "受控分段播放", "source.ui": "来源专属界面", "source.network": "平台网络请求",
    "account.session": "平台登录与会话", "account.edit": "按用户操作修改平台收藏与歌单",
    "edit.diagnostics": "用户选开的加密编辑日志",
}

PERMISSION_LABELS = {
    "music.sources.v1": "登记音乐来源", "music.catalog.v1": "提供歌曲目录",
    "music.search.v1": "接收向此来源提交的搜索词", "music.playback.v1": "提供请求的音频并核对播放资格",
    "music.metadata.v1": "提供歌词和封面",
    "events": "宿主事件与连接状态", "storage": "独立存档与缓存", "settings": "设置入口",
    "menu": "菜单与交互", "notification": "菜单提醒", "notice.v1": "界面通知",
    "scene": "场景接入", "scene.ui": "可执行 QML 与播放状态", "surface": "显示区域请求",
    "theme": "主题描述", "rhythm": "节奏与场景帧", "activity.v1": "播放活动与音乐库快照",
    "media.v1": "媒体信息与播放请求", "services.provide": "提供扩展服务",
    "services.use": "调用扩展服务", "events.publish": "发布服务事件",
    "events.subscribe": "接收服务事件", "control.refresh": "刷新扩展界面",
}


def declared(spec):
    if spec.protected_source:
        return spec.capabilities | spec.protected_source.permissions
    return spec.capabilities


def runtimes(spec):
    return (["Qt WebEngine（宿主运行组件）"] if spec.protected_source
            and "qt.webengine" in spec.protected_source.runtime else [])


def permissions(values):
    return "、".join(f"{PERMISSION_LABELS.get(key, _ADAPTER_LABELS.get(key, key))} ({key})" for key in sorted(values)) or "无额外权限"


def _passive_svg(data):
    # Only simple geometric SVG goes to the QML image decoder before activation.
    from xml.etree import ElementTree as xml
    if not data.isascii() or any(mark in data for mark in (b"<!", b"<?", b"&", b"\\", b"(", b")")):
        return False
    try:
        svg = xml.fromstring(data)
    except xml.ParseError:
        return False
    ns = "{http://www.w3.org/2000/svg}"
    attributes = {"x", "y", "rx", "ry", "r", "cx", "cy", "x1", "x2", "y1", "y2", "width", "height",
                  "viewBox", "points", "d", "fill", "stroke", "stroke-linejoin", "stroke-linecap",
                  "stroke-width", "opacity", "fill-rule"}
    if svg.tag != ns + "svg" or not all(re.fullmatch(r"[1-9]\d{0,2}", svg.get(k, "")) for k in ("width", "height")):
        return False
    for index, node in enumerate(svg.iter()):
        if (index > 128 or node.tag.removeprefix(ns) not in
                {"svg", "g", "rect", "path", "circle", "ellipse", "line", "polyline", "polygon"}
                or not node.attrib.keys() <= attributes or index and node.tag == ns + "svg"):
            return False
    return True


def _passive_png(data):
    if len(data) < 45 or data[:16] != b"\x89PNG\r\n\x1a\n\0\0\0\rIHDR":
        return False
    width, height = unpack_from(">II", data, 16)
    if not (0 < width <= 512 and 0 < height <= 512):
        return False
    # Drop images with unbounded ancillary profiles/text or animation.
    i = 8
    while i + 12 <= len(data):
        length, kind = unpack_from(">I4s", data, i)
        end = i + 8 + length
        if (end + 4 > len(data) or kind not in (b"IHDR", b"IDAT", b"PLTE", b"tRNS", b"IEND", b"sRGB", b"gAMA")
                or kind == b"IHDR" and i != 8 or zlib.crc32(data[i + 4:end]) != unpack_from(">I", data, end)[0]):
            return False
        i = end + 4
        if kind == b"IEND":
            return i == len(data) and length == 0
    return False


def icon_url(name: str, data: bytes, *, external: bool):
    svg = name.endswith(".svg")
    if len(data) > MAX_ICON or external and not (_passive_svg(data) if svg else _passive_png(data)):
        return ""  # Host-owned generic icon. Never hand unknown content or a URL to QML.
    kind = "svg+xml" if svg else "png"
    return f"data:image/{kind};base64," + b64encode(data).decode("ascii")


def review(package, *, official, old, prior, problem):
    spec = package.manifest
    new = declared(spec) - declared(old.manifest) if old else set()
    required, optional = runtimes(spec), []
    for bucket, deps in ((required, spec.dependencies), (optional, spec.optional_dependencies)):
        bucket.extend(f"{k} ≥ {v}" for k, v in deps.items())
    for category, items in (("服务", spec.contracts.consumes), ("能力", spec.contracts.capabilities)):
        for key, item in items.items():
            (optional if item.optional else required).append(f"{category} {key} ≥ {item.minimum}")
    risk = []
    if not official:
        risk.append("此扩展由第三方提供，未经 Qonic 官方审核。请仅安装你信任的扩展。")
        if not package.publisher:
            risk.append("未签名，无法验证发布者身份。" + ("无法确认新旧作者相同，原有存档可能被读取。" if prior else ""))
        elif prior and prior.publisher == package.publisher:
            risk.append("签名与此前的发布者密钥一致，不代表代码安全。")
        else:
            risk.append("首次使用此签名密钥，签名不能证明作者真实身份。"
                        + ("此前版本未签名，无法确认作者连续性。" if prior else ""))
        risk.append("启用后 Python 或 QML 代码在播放器进程内运行，可访问本机文件和网络。SDK 权限不是系统沙箱。")
    if spec.protected_source:
        risk.append("Qonic 提供接入实现，未获平台官方认证。登录和账号编辑需要单独授权。"
                    "同进程运行的其他扩展可能访问敏感信息，请仅启用可信代码。")
    if new:
        risk.append("更新新增权限，请重新确认。")
    title = "官方扩展" if official else ("已签名第三方扩展" if package.publisher else "未签名第三方扩展")
    if spec.protected_source:
        title = "Qonic 第一方接入 · " + ("受信发布者" if package.publisher else "已登记原包")
    return dict(id=spec.id, name=spec.display_name, version=spec.version, author=spec.author or "Qonic Player",
                description=spec.description, identity=title, official=official,
                iconUrl=icon_url(spec.icon, package.payload[spec.icon], external=not official),
                sdk=spec.contracts.sdk, api=spec.api_version, minHost=spec.min_host_version,
                digest=package.digest, archive=package.archive_digest, publisher=package.publisher,
                signature=ALGORITHM if package.publisher else "未签名", permissions=permissions(declared(spec)),
                added=permissions(new) if new else "", required="、".join(required) or "无",
                optional="、".join(optional) or "无", priorVersion=old.manifest.version if old else "",
                problem=problem, risk="\n".join(risk), confirm=not official or bool(new or spec.protected_source), complete=False)
