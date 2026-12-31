"""A one-use file preview. Never store a download path or interpret it as publisher identity."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from secrets import token_urlsafe

from qonic_extension_api._package import MAX_ARCHIVE, inspect_package
from . import _installation_files as fs
from .approvals import Pin
from .dependencies import plan
from .installation import InstallError, Record
from .manifest import version
from .package_view import review
from .protected import authenticate, runtime_issue


@dataclass(frozen=True, slots=True)
class Preview:
    path: Path
    digest: str
    old: Record | None
    prior: Pin | None
    token: str


def _load(host, path):
    with fs.checked():
        fs.local(path)
        if path.suffix.lower() != ".qonicext" or path.is_relative_to(host.catalog.store.root):
            raise InstallError("请选择独立的本机 .qonicext 文件")
        data = fs.read(path, MAX_ARCHIVE)
    try:
        package = inspect_package(data)
    except ValueError as exc:
        raise InstallError(str(exc)) from None
    return package


def _compatibility(host, spec, old):
    key = spec.id
    if key in host.restart or host.preferences.get(key).remove:
        return "该扩展正在等待重启或卸载"
    if issue := runtime_issue(spec):
        return issue
    before = plan(host.specs)
    after = plan({**host.specs, key: spec})
    if key in after.reasons:
        return after.reasons[key]
    if broken := after.reasons.keys() - before.reasons.keys():
        return "更新将破坏已有依赖 · " + "、".join(sorted(broken))
    for dep in sorted(after.edges[key]):
        if host.preferences.get(dep).remove or host.installed[dep].activation_issue:
            return f"必要依赖 {dep} 尚未就绪"
    if old and version(spec.version) <= version(old.manifest.version):
        return "相同版本不能替换，降级可能造成存档不兼容"
    return ""


def _check(host, package):
    catalog, spec = host.catalog, package.manifest
    key = spec.id
    old = host.installed.get(key)
    if old and old.error:
        raise InstallError("已有扩展登记异常，无法覆盖")
    protected = authenticate(spec, package.digest, package.publisher, package.signature)
    official = catalog.official.get(package.digest) == key
    prior = None
    if not official:
        if (key.startswith("qonic.") and not protected or key in catalog.official.values()
                or package.digest in catalog.store.trusted or old and not old.approval):
            raise InstallError("扩展冒用官方标识或与受保护的扩展来源冲突")
        with fs.checked():
            prior = catalog.store.publisher(key)
        if old and prior != old.approval:
            raise InstallError("安装记录已变化，请重启后检查")
        if prior:
            prior.check(package)
    if old and old.digest == package.digest:
        raise InstallError("已安装相同版本，无需重复安装")
    problem = _compatibility(host, spec, old)
    return old, prior, review(package, official=official or protected, old=old, prior=prior, problem=problem)


class LocalInstaller:
    def __init__(self, host):
        self.host = host
        self.preview: Preview | None = None

    def inspect(self, path: Path):
        self.preview = None
        self.host.start()
        package = _load(self.host, path)
        old, prior, view = _check(self.host, package)
        token = token_urlsafe(24)
        if not view["problem"]:
            self.preview = Preview(path, package.archive_digest, old, prior, token)
        return dict(view, token=token)

    def cancel(self):
        self.preview = None

    def install(self, token: str, *, accepted: bool):
        pending, self.preview = self.preview, None
        if not pending or pending.token != token:
            raise InstallError("安装确认已失效，请重新选择扩展包")
        host = self.host
        host.start()
        package = _load(host, pending.path)
        if package.archive_digest != pending.digest or host.catalog.installed() != host.installed:
            raise InstallError("文件或本机安装已改变，请重新确认")
        old, prior, view = _check(host, package)
        if old != pending.old or prior != pending.prior or view["problem"]:
            raise InstallError("安装条件已改变，请重新确认")
        if view["confirm"] and accepted is not True:
            raise InstallError("请先确认扩展风险和申请的权限")
        key = package.manifest.id
        try:
            host.preferences.verify()
        except (OSError, ValueError):
            raise InstallError("扩展偏好已改变，请重启后重试") from None
        try:
            current = host.catalog.store.install_package(package, expected=old, prior=prior)
        except InstallError:
            # Same commit point as the registered-directory path. A failed
            # post-rename cleanup can leave a fully committed new image.
            found = host.catalog.installed().get(key)
            if not found or found.digest != package.digest:
                raise
            host.catalog.store.payload(found)
            current = found
        host.finish_file_install(current)
        return dict(view, complete=True, restart=key in host.restart,
                    canEnable=key not in host.restart and not (host.recovery and current.approval))
