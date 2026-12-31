"""Small UI values only. No callbacks, installer objects or raw plugin errors."""
from __future__ import annotations

from qonic_extension_api import ErrorCode, SDKError

from .archives import has_data, retained
from .dependencies import plan
from .host import ExtensionHost
from .installation import InstallError
from .loader import different_generation
from .manifest import version
from .package_view import icon_url, permissions, declared, runtimes
from .state import available_backups


def activity(host: ExtensionHost):
    """Private Qt adapter values. Never merge these into menus or public scene data."""
    feeds, banner, card = [], {}, None
    play = False
    for session in host.active.values():
        ctx = session.context
        if ctx.activity and ctx.activity.live:
            feeds.append(ctx.activity)
        if ctx.banner:
            banner = dict(ctx.banner[0])
        if ctx.card and ctx.presenting and ctx.presenting == ctx.card[0]:
            card, play, ctx.media_play = ctx.card, ctx.media_play, False
    return dict(feeds=tuple(feeds), banner=banner, card=card, play=play)


def contributions(host: ExtensionHost):
    entries, badges, pulses = [], [], []
    for key, session in host.active.items():
        ctx = session.context
        for ident, entry in ctx.menus.items():
            route = key + "/" + ident
            entries.append(((entry.position, entry.order, route), dict(
                route=route, title=entry.title, icon=entry.icon, enabled=entry.enabled, kind=entry.kind)))
            if entry.kind:
                badges.append((entry.priority, entry.kind == "special", entry.kind))
        pulse = ctx.take_pulse()
        if pulse is not None:
            pulses.append(pulse)
    return dict(menus=[data for _, data in sorted(entries)],
                unread=max(badges)[2] if badges else "", pulse=max(pulses)[1] if pulses else None)


def _state(host, key, installed, incompatibility):
    if not installed:
        return "INCOMPATIBLE" if incompatibility else "NOT_INSTALLED"
    if installed.error:
        return "FAILED"
    if key in host.transition:
        return host.transition[key]
    if different_generation(key, installed.digest):
        return "UPDATE_PENDING"
    if key in host.restart or host.preferences.get(key).remove:
        return "RESTART_REQUIRED"
    if incompatibility:
        return "INCOMPATIBLE"
    if key in host.failures:
        return "FAILED"
    if key in host.active:
        return "ACTIVE"
    return "READY" if host.wanted(key) else "DISABLED"


def _icon(store, record):
    if not record.manifest:
        return ""
    try:
        data = store.icon(record)
    except InstallError:
        return ""
    return icon_url(record.manifest.icon, data, external=bool(record.approval))


def _connections(deps, active, specs):
    labels = []
    for dep, minimum in deps.items():
        linked = dep in active and version(specs[dep].version) >= version(minimum)
        label = dep + (" ≥ " + minimum if minimum != "0.0.0" else "")
        labels.append(label + ("（已连接）" if linked else "（未连接）"))
    return "、".join(labels)


def _requirements(host, spec, active, specs, *, optional):
    packages = spec.optional_dependencies if optional else spec.dependencies
    labels = [_connections(packages, active, specs)]
    if not optional:
        labels.extend(runtimes(spec))
    for key, need in spec.contracts.consumes.items():
        if need.optional == optional:
            state = "未连接"
            session = host.active.get(spec.id)
            if session and session.context._services and session.context._services._ready:
                try:
                    status = session.context.services.discover(key)
                except SDKError:
                    pass  # May have retired between the UI snapshot and the lookup.
                else:
                    state = "已连接" if status.available else {
                        ErrorCode.VERSION_INCOMPATIBLE: "版本不兼容",
                        ErrorCode.PROVIDER_FAILED: "提供方异常",
                        ErrorCode.SERVICE_DISABLED: "未启用",
                        ErrorCode.SERVICE_NOT_FOUND: "未安装",
                    }.get(status.error, state)
            labels.append(f"{key} ≥ {need.minimum}（{state}）")
    return "、".join(filter(None, labels))


def management(host: ExtensionHost):
    catalog, specs = host.catalog, host.specs
    graph = plan(specs)
    reasons = graph.reasons
    errors = list(catalog.errors)
    if host.preferences.damaged:
        errors.append("扩展偏好文件无效或已改变，已保留原文件并暂停更改")
    rows = []
    for key in sorted(host.installed.keys() | catalog.offers.keys(), key=lambda k: (k not in host.installed, k)):
        installed = host.installed.get(key)
        offer = catalog.offers.get(key)
        record = installed or offer
        spec = record.manifest
        session = host.active.get(key)
        wanted = host.wanted(key)
        skipped = bool(host.recovery and record.approval)
        update = bool(installed and offer and offer.digest != installed.digest)
        problem = host.offer_problem(key) if offer else ""
        issue = (installed.activation_issue or reasons.get(key, "")) if installed else problem
        state = _state(host, key, installed, issue)
        restart = state in ("RESTART_REQUIRED", "UPDATE_PENDING")
        affected = [specs[dep].display_name for dep in graph.affected(key)]
        unavailable = host.missing_services(spec) if spec else []
        options = []
        detail = record.error or host.restart.get(key) or issue or host.failures.get(key, "")
        if session:
            detail = session.context.message
            for ident, (title, description, action) in session.context.options.items():
                options.append(dict(title=title, description=description,
                                    route=key + "/settings/" + ident if action else ""))
        elif skipped:
            detail = "恢复模式已跳过此扩展，普通启动前可先停用"
        elif state == "READY":
            missing = sorted(spec.dependencies.keys() - host.active.keys())
            detail = "请先启用 " + "、".join(missing) if missing else "已就绪，按需加载"
            if unavailable:
                detail = "必要服务尚未启用或登记失败 · " + "、".join(unavailable)
        elif restart and not detail:
            detail = "重启后完成版本切换"
        editable = not host.preferences.damaged and not record.error
        rows.append(dict(
            id=key, name=spec.display_name if spec else key, source=catalog.origin(record),
            version=spec.version if spec else "", description=spec.description if spec else "",
            author=(spec.author or ("Qonic Player" if record.digest in catalog.official else "")) if spec else "",
            permissions=permissions(declared(spec)) if spec else "",
            publisher=record.approval.publisher if record.approval else "",
            thirdParty=record.third_party, skipped=skipped,
            clearsLogin=bool(spec and spec.protected_source and "account.session" in declared(spec)),
            canClear=bool(record.approval and not wanted and not session and not restart and has_data(host, key)),
            iconUrl=_icon(catalog.store, record), installed=bool(installed), wanted=wanted,
            active=bool(session), state=state, detail=detail, restart=restart, options=options,
            guidance=session.context.guidance if session else "",
            hasBackups=bool(installed and spec and "storage" in spec.capabilities
                            and available_backups(host.root, key, host.profile)),
            requires=_requirements(host, spec, host.active, specs, optional=False) if spec else "",
            optional=_requirements(host, spec, session.context.links if session else (), specs,
                                   optional=True) if spec else "",
            affected="、".join(affected), update=update,
            available=offer.manifest.version if update else "",
            offerIssue=problem if installed and (update or key in catalog.conflicts) else "",
            canInstall=bool(editable and offer and not problem and (update or not installed) and not restart),
            canToggle=bool(editable and installed and not restart and (wanted or not issue and not skipped)),
            canActivate=bool(editable and installed and wanted and not session and not restart
                             and not skipped and not issue and not unavailable and host.active.keys() >= spec.dependencies.keys()),
            canRemove=bool(editable and installed and not affected and not host.preferences.get(key).remove),
        ))
    return dict(rows=rows, archives=list(retained(host)), recovery=host.recovery,
                problem=" · ".join(dict.fromkeys(errors)))
