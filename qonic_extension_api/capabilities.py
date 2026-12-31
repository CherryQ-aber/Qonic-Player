"""The SDK inventory. All entries are pure, immutable and usable without Qt."""
from __future__ import annotations

from dataclasses import dataclass
import re
from types import MappingProxyType
from typing import Literal, Mapping, Protocol

from .errors import ErrorCode, SDKError

SDK_VERSION = "1.2.0"
_VERSION = re.compile(r"(?:0|[1-9][0-9]{0,6})(?:\.(?:0|[1-9][0-9]{0,6})){2}")


def compatible(version: str, minimum: str) -> bool:
    """Return same-major, at-least-minimum compatibility for a capability or service."""
    if any(type(v) is not str or not _VERSION.fullmatch(v) for v in (version, minimum)):
        raise SDKError(ErrorCode.INVALID_ARGUMENT)
    actual, required = (tuple(map(int, v.split("."))) for v in (version, minimum))
    return actual[0] == required[0] and actual >= required


@dataclass(frozen=True, slots=True)
class Capability:
    """Static SDK metadata. Availability is determined by a live Access, not this record."""

    capability_id: str
    version: str | None
    status: Literal["available", "adapter", "planned", "deprecated"]
    provider: str
    required_permissions: tuple[str, ...]
    dependencies: tuple[str, ...]
    supported_operations: tuple[str, ...]
    thread_policy: str
    lifecycle_scope: str
    failure_policy: str
    documentation: str
    introduced_version: str | None
    deprecated_version: str | None = None


class Access(Protocol):
    """Read access for one activation. Recheck after state changes."""

    @property
    def declared(self) -> frozenset[str]:
        """Permission IDs requested by this manifest."""
        ...

    @property
    def granted(self) -> frozenset[str]:
        """Effective host permissions. Does not imply business consent."""
        ...

    def allows(self, capability_id: str, operation: str | None = None, *, minimum: str = "1.0.0") -> bool:
        """Test contract, grant and port availability before supplying operation arguments."""
        ...


def _cap(key: str, operations: str, page: str, *, requires: tuple[str, ...] = (),
         thread: str = "宿主操作线程", scope: str = "本次激活", failure: str = "拒绝本次调用",
         builtin: bool = False, adapter: bool = False, since: str = "1.0.0") -> Capability:
    return Capability(key, since, "adapter" if adapter else "available", "host",
                      () if builtin else (key,), requires, tuple(operations.split()),
                      thread, scope, failure, page + ".md", since)


# Names only. These cannot be declared, granted, subscribed to, or invoked.
_PLANNED = ("themes", "visual", "interaction", "achievements",
            "entitlements", "inventory", "localization")

_ENTRIES = (
    _cap("lifecycle", "profile test_root demo status defer", "LIFECYCLE", builtin=True),
    _cap("resources", "resource", "api/storage", builtin=True, failure="拒绝越界或校验失败的资源"),
    _cap("capabilities", "capabilities.declared capabilities.granted capabilities.allows", "PERMISSIONS",
         builtin=True, failure="未开放或未授权返回 False"),
    _cap("dependencies", "connected", "api/dependencies", builtin=True, failure="未连接返回 False"),
    _cap("runtime.v1", "runtime_available", "api/music", builtin=True, since="1.2.0",
         failure="未知或缺失返回 False"),
    _cap("music.sources.v1", "register_music_source music_source set_music_available", "api/music",
         since="1.2.0", scope="本次登记", failure="拒绝重复或跨包登记"),
    _cap("music.catalog.v1", "register_music_source", "api/music", requires=("music.sources.v1",),
         since="1.2.0", thread="控制线程登记，目录工作线程读取", failure="拒绝错误目录页"),
    *(_cap("music." + key + ".v1", "register_music_source" + (" music_playback_state" if key == "playback" else ""),
           "api/music", requires=("music.catalog.v1",), since="1.2.0", thread="控制线程登记，来源工作线程读取",
           failure="拒绝越权登记、失效或不匹配的结果") for key in ("search", "playback")),
    _cap("music.metadata.v1", "register_music_source", "api/music", requires=("music.playback.v1",),
         since="1.2.0", thread="随播放资源返回", failure="拒绝未声明或越界的歌词和封面"),
    *(Capability("music." + key + ".v1", None, "planned", "unassigned", (), (), (), "未定义",
                 "未开放", "不可调用", "proposals/music.md", None)
      for key in ("account", "quality", "discovery", "mutations")),
    _cap("events", "subscribe", "api/events", scope="订阅至释放", failure="异常撤销观察者及必要下游"),
    _cap("storage", "storage has_settings", "api/storage", scope="当前档案，内容可持久化"),
    _cap("settings", "settings", "api/menu", scope="管理项登记至释放"),
    _cap("menu", "menu update_menu", "api/menu", scope="菜单登记至释放"),
    _cap("notification", "unread notify", "api/menu", requires=("menu",), scope="菜单有效期"),
    _cap("surface", "request_surface leave_scene", "api/scene", adapter=True, failure="默认拒绝租约"),
    _cap("scene", "request_scene leave_scene", "api/scene", adapter=True, failure="默认拒绝同步租约"),
    _cap("scene.ui", "scene open_scene invalidate_scene sceneBridge.state sceneBridge.active sceneBridge.playing "
         "sceneBridge.reducedMotion sceneBridge.demo sceneBridge.integrated sceneBridge.pending sceneBridge.asset "
         "sceneBridge.send sceneBridge.presented sceneBridge.cancelPresentation sceneBridge.close",
         "api/scene", requires=("scene", "menu"), thread="宿主操作线程，QML 桥只在界面线程",
         scope="票据有效期", failure="拒绝或撤回场景"),
    _cap("theme", "theme", "api/scene", adapter=True, failure="仅登记描述"),
    _cap("rhythm", "rhythm", "api/scene", adapter=True, failure="无采样返回 None"),
    _cap("activity.v1", "activity_scope activity_suspended inhibit_activity observe_activity drain_activity "
         "holdings holdings_revision confirm_holdings wake_activity", "api/activity",
         requires=("storage", "events"), thread="控制操作、活动投递、历史预览分离",
         scope="本档案当前授权", failure="停止接收并报告未确认记录"),
    _cap("media.v1", "capture_metadata present_media hide_media sceneBridge.mediaInfo", "api/activity",
         requires=("activity.v1", "scene.ui"), scope="本次授权或有效舞台", failure="撤销卡片或拒绝请求"),
    _cap("notice.v1", "notice dismiss_notice", "api/menu", requires=("notification",), scope="当前提示令牌"),
    _cap("control.refresh", "on_refresh request_refresh", "api/refresh", since="1.1.0",
         thread="控制线程登记和投影，工作线程可请求，纯查询除外", scope="本次登记",
         failure="失效或无权限拒绝，重复待办合并"),
    _cap("services.provide", "services.provide", "api/services", scope="服务登记至撤销",
         failure="拒绝未声明或冲突的服务"),
    _cap("services.use", "services.discover services.watch services.query services.command", "api/services",
         thread="非阻塞提交，按接收方串行", scope="双方当前激活及服务登记", failure="SDKError 或 Outcome"),
    _cap("events.publish", "services.publish", "api/events", requires=("services.provide",),
         thread="提供方非阻塞发布", scope="服务登记至撤销", failure="拒绝或部分投递"),
    _cap("events.subscribe", "services.subscribe", "api/events", requires=("services.use",),
         thread="按接收方串行", scope="订阅至释放", failure="异常隔离，过期丢弃"),
    *(Capability(key, None, "planned", "unassigned", (), (), (), "未定义", "未开放",
                 "不可调用", "proposals/visual.md" if key in ("themes", "visual", "interaction")
                 else "proposals/gameplay.md", None) for key in _PLANNED),
)
CAPABILITIES: Mapping[str, Capability] = MappingProxyType({entry.capability_id: entry for entry in _ENTRIES})
PERMISSIONS = frozenset(p for entry in _ENTRIES for p in entry.required_permissions)
