"""File-only adapter authority. Neither a local approval nor a declared ID confers it."""
from __future__ import annotations

from dataclasses import dataclass, field
from threading import Event
from typing import Callable, Mapping

from qonic_extension_api._package import document, release_integrity
from qonic_extension_api._publisher import verify
from qonic_player.bootstrap.extension_catalog import (
    SOURCE_INSTALLED_PREVIEWS, SOURCE_OWNERS, SOURCE_PREVIEWS, SOURCE_PUBLISHERS,
)
from ._installation_files import InstallError


def authenticate(spec, digest, publisher, signature, *, installed=False):
    """Reverify the owner even on cold start, rollback and staged-image reads."""
    adapter = spec.protected_source
    if spec.id not in SOURCE_OWNERS:
        if adapter:
            raise InstallError("该扩展无权接管受保护的历史音乐源")
        return False
    if not adapter or SOURCE_OWNERS[spec.id] != adapter.source:
        raise InstallError("受保护的音乐源与扩展身份不匹配")
    if not publisher:
        if not signature and SOURCE_PREVIEWS.get(spec.id) == digest:
            return True
        if not signature and SOURCE_INSTALLED_PREVIEWS.get(digest) == spec.id:
            if installed:
                return True
            raise InstallError("旧版接入仅供已安装用户升级，请选择当前播放器对应的新版原包")
        raise InstallError("未登记的第一方扩展版本，需要受信任的发布者签名")
    if SOURCE_PUBLISHERS.get(spec.id) != publisher:
        raise InstallError("发布者未获授权，不能接管受保护的音乐源")
    try:
        # Only the deterministic package builder encoding is accepted on this lane.
        verify(document(signature, "signature.json"),
               release_integrity(digest, spec.files, publisher), publisher)
    except ValueError:
        raise InstallError("第一方发布者凭证无法核验，请重新获取原包") from None
    return True


def runtime_issue(spec):
    if spec and spec.protected_source:
        from .music import runtime_available
        if not all(map(runtime_available, spec.protected_source.runtime)):
            return "缺少 Qt WebEngine 运行组件，此来源无法启用。可继续使用本地播放器"
    return ""


@dataclass(frozen=True, slots=True, eq=False)
class PlatformBinding:
    """Private activation ticket. QObject construction is deferred to the GUI thread."""

    owner: str
    source_id: str
    name: str
    version: str
    icon: str
    factory: Callable
    components: Mapping[str, bytes] = field(repr=False)
    retired: Event = field(default_factory=Event)
