"""Serialized extension operations. Run these outside the playback and UI threads."""
from __future__ import annotations

from dataclasses import dataclass, replace
from math import isfinite
import os
from pathlib import Path
from threading import current_thread
from time import monotonic
from types import MappingProxyType

from qonic_extension_api import ERRORS, PERMISSIONS, ErrorCode, Event, Plugin, SDKError
from .catalog import Catalog, Development
from .public_context import PublicContext
from .context import Commands, PresentationPort, text
from .dependencies import dependents, plan, resolve
from .installation import BusyError, InstallError, Record
from .loader import VerifiedCode, different_generation
from .local_install import LocalInstaller
from .protected import PlatformBinding, SOURCE_OWNERS
from .manifest import valid_id, version
from .scenes import Scenes
from .state import Intent, Preferences, checked


class HostError(ValueError):
    """A short public explanation, never a plugin exception or local path."""


@dataclass(slots=True)
class Session:
    context: Commands
    code: VerifiedCode
    plugin: Plugin | None = None

    def release(self, timeout: float = .15) -> bool:
        self.context._drop_music()
        workers = self.context._music_workers
        deadline = monotonic() + timeout

        def after_services():
            if workers and not workers.quiesce(self._cleanup, max(0., deadline - monotonic())):
                return False
            return self._cleanup()

        peer = self.context._services
        if self.context.activity is not None:
            self.context.activity.stop_intake()
        if peer is not None and not peer._retire(after_services, timeout):
            return False
        return after_services()

    def _cleanup(self) -> bool:
        self.context._control = current_thread()
        self.context._retiring = True
        ok = True
        if self.plugin is not None:
            for phase in ("deactivate", "shutdown"):
                try:
                    getattr(self.plugin, phase)()
                except BaseException:
                    ok = False
        clean = self.context.revoke()
        self.code.close()
        return ok and clean


class ExtensionHost:
    def __init__(self, root: Path, *, profile="local", sources: tuple[Path, ...] = (),
                 development: Development | None = None, port=PresentationPort(), activity_port=None,
                 permissions: dict[str, frozenset[str]] | None = None):
        self._permissions = {key: frozenset(grant) for key, grant in (permissions or {}).items()}
        self.root, self.profile = checked(root), profile
        self.catalog = Catalog(root, sources, development)
        self.preferences = Preferences(root, profile)
        self.recovery = os.environ.get("QONIC_SKIP_THIRD_PARTY") == "1"
        self.files = LocalInstaller(self)
        self.port = port
        self.activity_port = activity_port
        self.scenes = Scenes(self)
        self.installed: dict[str, Record] = {}
        self.active: dict[str, Session] = {}
        self.failures: dict[str, str] = {}
        self.restart: dict[str, str] = {}
        self.transition: dict[str, str] = {}
        self._requested: set[str] = set()
        self._policy_failures: set[str] = set()
        self._started = self._closed = False
        self._catalog_ready = False
        self.registry = None
        self._shutdown_limit = None

    @property
    def specs(self):
        return {k: r.manifest for k, r in self.installed.items() if r.manifest}

    def wanted(self, key):
        intent = self.preferences.get(key)
        record = self.installed.get(key)
        return bool(intent.enabled and record and (not record.approval
                    or intent.generation == record.approval.generation))

    def _save(self, key, intent):
        record = self.installed.get(key)
        if intent.enabled and record and record.approval:
            intent = replace(intent, generation=record.approval.generation)
        try:
            self.preferences.set(key, replace(intent, allowed=self.preferences.get(key).allowed))
        except (OSError, ValueError):
            raise HostError("扩展偏好无法保存，原设置已保留") from None

    def start(self):
        if self._closed:
            raise HostError("扩展宿主已关闭")
        if self._started:
            for session in self.active.values():
                session.context._control = current_thread()
            return
        self.installed = self.catalog.installed()
        self._started = True
        for key, intent in tuple(self.preferences.values.items()):
            if intent.remove and key not in self.installed:
                self._save(key, Intent())
        for key, record in list(self.installed.items()):
            intent = self.preferences.get(key)
            if intent.starting:
                self.failures[key] = "上次启用未正常结束，已暂停自动加载"
                if record.approval:
                    self._disarm(key)
            elif intent.remove:
                if intent.remove != record.digest or dependents(self.specs, key):
                    self._save(key, Intent())
                    self.failures[key] = "待卸载版本或依赖已改变，保留当前程序"
                    continue
                try:
                    self._remove(record)
                except (InstallError, HostError) as exc:
                    self.restart[key] = str(exc)
        self._reconcile()

    def refresh(self):
        self.start()
        self.catalog.refresh()
        self._catalog_ready = True

    def offer_problem(self, key):
        if key in self.catalog.conflicts:
            return "多个来源提供同一扩展，请只保留一个来源"
        offered = self.catalog.offers.get(key)
        if not offered:
            return "没有已登记的本机安装来源"
        existing = self.installed.get(key)
        if existing:
            if existing.error:
                return existing.error
            if existing.digest != offered.digest:
                if version(offered.manifest.version) <= version(existing.manifest.version):
                    return "同版本冲突或版本回退，已保留当前安装"
                if self.preferences.get(key).remove:
                    return "当前版本待卸载"
        planned = {**self.specs, key: offered.manifest}
        graph = plan(planned)
        for dep in graph.edges[key]:
            if self.preferences.get(dep).remove:
                return f"必要依赖 {dep} 待卸载"
        return graph.reasons.get(key, "")

    def install(self, key):
        self.start()
        if not self._catalog_ready:
            self.refresh()
        if problem := self.offer_problem(key):
            raise HostError(problem)
        source = self.catalog.offers[key]
        old = self.installed.get(key)
        if old is None:
            # No orphaned intent should turn an installation into automatic consent.
            self._save(key, Intent())
        try:
            current = self.catalog.store.install(source.path, expected_digest=source.digest)
        except InstallError:
            # A fault just after the atomic commit may have published the entire new image.
            if old and old.digest == source.digest:
                raise
            found = self.catalog.installed().get(key)
            if not found or found.digest != source.digest:
                raise
            self.catalog.store.payload(found)
            current = found
        if old == current:
            return
        self._stop_chain(key)
        self.installed[key] = current
        self.failures.pop(key, None)
        if different_generation(key, current.digest):
            self.restart[key] = "新版本已安装，重启后生效"
        self._reconcile()

    def finish_file_install(self, current):
        key = current.id
        self._stop_chain(key)
        self._requested.discard(key)
        self.installed[key] = current
        self.failures.pop(key, None)
        self._disarm(key)
        if different_generation(key, current.digest):
            self.restart[key] = "已安装新版本，请重启后手动启用"
        self._sync_links()

    def _clear_credentials(self, record):
        if record.id in SOURCE_OWNERS:
            from qonic_player.app.services.session_files import SessionFiles
            try:
                SessionFiles(self.root, record.id).clear()
            except OSError:
                self.failures[record.id] = "已阻止恢复登录，本机凭据尚未清除。请检查权限后重试卸载"
                raise HostError(self.failures[record.id]) from None

    def _remove(self, record):
        try:
            self.preferences.verify()
        except (OSError, ValueError):
            raise HostError("扩展偏好已改变，已取消卸载，请重启后重试") from None
        try:
            self._clear_credentials(record)
            self.catalog.store.uninstall(record.id, expected_digest=record.digest)
        except InstallError as failure:
            # Cleanup may report a sharing violation after removal already committed.
            try:
                remaining = self.catalog.installed()
            except InstallError:
                raise failure
            if record.id in remaining:
                raise
        self.installed.pop(record.id, None)
        self.failures.pop(record.id, None)
        self.restart.pop(record.id, None)
        self._save(record.id, Intent())

    def uninstall(self, key):
        self.start()
        if key not in self.installed:
            return
        record = self.installed[key]
        if record.error:
            raise HostError(record.error)
        if affected := dependents(self.specs, key):
            raise HostError("以下扩展需要它，请先处理依赖 · " + "、".join(affected))
        self.disable(key)
        try:
            if key in self.restart and not different_generation(key, record.digest):
                raise BusyError("扩展资源未释放，重启后再卸载")
            self._remove(record)
            self._reconcile()
        except BusyError:
            self._save(key, Intent(remove=record.digest))
            self.restart[key] = "程序文件仍在使用，重启后重试卸载"
        except InstallError as exc:
            self.failures[key] = str(exc)
            raise

    def enable(self, key):
        self.start()
        record = self.installed.get(key)
        if not record or record.error:
            raise HostError(record.error if record else "请先安装扩展")
        if self.recovery and record.approval:
            raise HostError("恢复模式已跳过文件安装的外部扩展，请用普通入口启动后启用")
        if record.activation_issue:
            raise HostError(record.activation_issue)
        if key in self.active:
            return
        if key in self.restart or self.preferences.get(key).remove:
            raise HostError("请先重启播放器")
        if reason := resolve(self.specs)[1].get(key):
            raise HostError(reason)
        self._save(key, Intent(enabled=True))
        self.failures.pop(key, None)
        self._requested.add(key)
        self._reconcile()

    def set_permissions(self, key, allowed):
        """Apply an explicit host policy snapshot on the serial control lane."""
        if self._closed or not valid_id(key):
            raise HostError("扩展授权目标无效")
        allowed = frozenset(allowed)
        if not allowed <= PERMISSIONS:
            raise HostError("未知扩展权限")
        prior = self.preferences.get(key)
        if self._started and key in self.active:
            self._stop_chain(key)
        try:
            self.preferences.set(key, replace(prior, allowed=tuple(sorted(allowed))))
        except (OSError, ValueError):
            self.restart[key] = "已暂停，授权无法保存，请检查档案后重试"
            raise HostError(self.restart[key]) from None
        if key in self._policy_failures:
            self.failures.pop(key, None)
            self._policy_failures.discard(key)
        if self._started:
            self._reconcile()

    def _allowed(self, key):
        # Process-wide policy is an upper bound, even after explicit reauthorization.
        limit = self._permissions.get(key)
        saved = self.preferences.get(key).allowed
        if saved is None:
            return limit
        return frozenset(saved) if limit is None else limit.intersection(saved)

    def disable(self, key):
        self.start()
        if key not in self.installed:
            return
        self._requested.discard(key)
        if not self.preferences.get(key).remove:
            try:
                self._save(key, Intent())
            except HostError:
                self._stop_chain(key)
                self._sync_links()
                self.restart[key] = "已停止运行，停用偏好未能保存，请重启后检查"
                raise
        self._stop_chain(key)
        self._clear_credentials(self.installed[key])
        self.failures.pop(key, None)
        self._reconcile()

    def _stop(self, key):
        ticket = self.scenes.ticket
        if ticket and ticket.owner == key and not self.scenes.release(ticket):
            self.restart[key] = "扩展舞台未能完整释放，请重启"
        session = self.active.pop(key, None)
        if session:
            self.transition[key] = "DEACTIVATING"
            grace = .15 if self._shutdown_limit is None else max(0., min(.15, self._shutdown_limit - monotonic()))
            if not session.release(grace):
                self.restart[key] = "扩展未能完整释放资源，请重启"
            self.transition.pop(key, None)

    def _stop_chain(self, key):
        affected = set(dependents(self.specs, key)) | {key}
        for target in reversed(tuple(self.active)):
            if target in affected:
                self._stop(target)

    def _links(self, spec):
        return {dep for dep, minimum in {**spec.dependencies, **spec.optional_dependencies}.items()
                if dep in self.active and version(self.installed[dep].manifest.version) >= version(minimum)}

    def _activate(self, key):
        record = self.installed[key]
        if record.activation_issue or self.recovery and record.approval:
            return
        if different_generation(key, record.digest):
            self.restart[key] = "扩展版本已切换，请重启"
            return
        self.transition[key] = "ACTIVATING"
        spec, dev = record.manifest, self.catalog.dev
        session, phase = None, "校验"
        try:
            payload = self.catalog.store.payload(record)
            # Authenticate the entire image, but retain only Python and small
            # non-visual inputs between visits. Lazy reads are authenticated too.
            if "scene.ui" in spec.capabilities:
                payload = {path: data for path, data in payload.items()
                           if path.startswith("src/") or path.endswith((".txt", ".json"))}
            self._save(key, Intent(enabled=True, starting=True))
            preview = bool(dev and key == dev.demo_owner and record.digest in dev.trusted
                           and record.digest not in self.catalog.official)
            context = Commands(spec, self.root, self.profile, payload,
                               dev.legacy if dev and key == dev.legacy_owner else None,
                               dev.test_root if dev and (not dev.demo_owner or preview) else None, self.port,
                               demo=preview, activity_port=None if preview else self.activity_port,
                               allowed=self._allowed(key),
                               reload_resource=lambda name: self.catalog.store.payload(record)[name])
            context.links = self._links(spec)
            session = Session(context, VerifiedCode(spec, record.digest, payload))
            phase = "权限检查"
            if spec.protected_source and (not record.approval or context._grants != spec.capabilities
                                          or spec.contracts.provides or spec.contracts.consumes):
                raise SDKError(ErrorCode.PERMISSION_DENIED)
            needed = [n for n in spec.contracts.consumes.values() if not n.optional]
            if (spec.contracts.provides and "services.provide" not in context._grants
                    or any(op.mode == "event" for svc in spec.contracts.provides.values()
                           for op in svc.operations) and "events.publish" not in context._grants
                    or needed and "services.use" not in context._grants
                    or any(mode == "event" for need in needed for _, mode in need.operations)
                    and "events.subscribe" not in context._grants):
                raise SDKError(ErrorCode.PERMISSION_DENIED)
            if {"services.use", "services.provide", "control.refresh"} & context._grants:
                if self.registry is None:
                    from .interop import Registry
                    self.registry = Registry(self.activity_port.wake if self.activity_port else None)
                    self._sync_registry()
                context._services = self.registry.attach(spec, context._grants)
            for capability, need in spec.contracts.capabilities.items():
                if not need.optional and not context.capabilities.allows(capability, minimum=need.minimum):
                    raise SDKError(ErrorCode.CAPABILITY_UNAVAILABLE)
            self._policy_failures.discard(key)
            phase = "初始化"
            session.plugin = session.code.create()
            phase = "注册"
            session.plugin.register(PublicContext(context))
            phase = "启用"
            session.plugin.activate()
            if adapter := spec.protected_source:
                from .package_view import icon_url
                plugin = session.plugin
                if (plugin.source_id != adapter.source or plugin.permissions != adapter.permissions
                        or plugin.runtime != adapter.runtime or plugin.capabilities != context._grants
                        or not callable(plugin.create_source)):
                    raise SDKError(ErrorCode.PERMISSION_DENIED)
                components = {name: data for name, data in payload.items() if name.endswith(".qml")}
                context._music = PlatformBinding(
                    key, adapter.source, spec.display_name, spec.version,
                    icon_url(spec.icon, payload[spec.icon], external=True),
                    plugin.create_source, MappingProxyType(components))
            if action := context.subscriptions.get("host.ready"):
                action(Event("host.ready", MappingProxyType({})))
            self._save(key, Intent(enabled=True))
            if context._services is not None:
                phase = "服务登记"
                try:
                    self.registry.commit(context._services)
                except BaseException:
                    # Publication must follow durable intent, but rejection is still
                    # a failed activation. Do not start this package again on boot.
                    self._save(key, Intent(enabled=True, starting=True))
                    raise
            self.active[key] = session
        except BaseException as exc:
            if session and not session.release():
                self.restart[key] = "扩展未能完整释放资源，请重启"
            # A blocked grant is not a plugin crash. No entry code ran yet.
            if phase == "权限检查" and isinstance(exc, SDKError):
                self._policy_failures.add(key)
                self._save(key, Intent(enabled=True))
            # A caught third-party failure must not retry on the next launch.
            # A process crash still leaves the durable starting marker.
            if record.approval:
                self._disarm(key)
            if isinstance(exc, SDKError) and type(exc.code) is ErrorCode:
                self.failures[key] = ERRORS[exc.code].user_hint or f"扩展{phase}失败"
            else:
                self.failures[key] = (str(exc) if phase == "校验" and isinstance(exc, (InstallError, HostError))
                                      else f"扩展{phase}失败，已撤销本次加载")
        finally:
            self.transition.pop(key, None)

    def missing_services(self, spec):
        if self.registry is None:
            return [key for key, need in spec.contracts.consumes.items() if not need.optional]
        return self.registry.missing(spec)

    def _sync_registry(self, graph=None):
        if self.registry is not None:
            graph = graph or plan(self.specs)
            self.registry.sync(graph.providers, set(self.failures), graph.codes)

    def _reconcile(self):
        if self._closed:
            return
        specs = self.specs
        graph = plan(specs)
        order = graph.order
        if self.registry is not None:
            for key in self.registry.collect_failures():
                if key in self.active:
                    self._callback_failure(key)
            # Resolve the entire invalid closure before releasing any node.
            # A package-only dependent may have no endpoint to invalidate.
            blocked = set(graph.reasons)
            for key, session in self.active.items():
                peer = session.context._services
                if not self.active.keys() >= graph.edges[key] or peer is not None and not peer._live:
                    blocked.add(key)
            for key in tuple(blocked):
                blocked.update(graph.affected(key))
            for key in reversed(tuple(self.active)):
                if key in blocked:
                    self._stop(key)
            self._sync_registry(graph)
        needed = {k for k in order if self.wanted(k)
                  and (specs[k].activation == "onPlayerReady" or k in self._requested)}
        for key in reversed(order):
            if key in needed:
                needed.update(graph.edges[key])
        for key in order:
            if (key in needed and key not in self.active and key not in self.failures
                    and key not in self.restart and self.wanted(key)
                    and self.active.keys() >= graph.edges[key]
                    and not self.missing_services(specs[key])):
                self._activate(key)
        self._sync_links()

    def _sync_links(self):
        # A broken observer is detached, then downstream links are recomputed.
        while True:
            for key, session in tuple(self.active.items()):
                ctx = session.context
                links = self._links(self.installed[key].manifest)
                if links == ctx.links:
                    continue
                ctx.links = links
                if not self._deliver(key, Event("links.changed", MappingProxyType({}))):
                    break
            else:
                self._sync_registry()
                return

    def _deliver(self, key, event):
        session = self.active.get(key)
        if session and (action := session.context.subscriptions.get(event.name)):
            try:
                action(event)
            except BaseException:
                self._callback_failure(key)
                return False
        return True

    def _disarm(self, key):
        self._requested.discard(key)
        try:
            self._save(key, Intent())
        except HostError:
            self.restart[key] = "已停止运行，停用偏好无法保存，请使用恢复启动"

    def _callback_failure(self, key):
        self.failures[key] = "扩展回调失败，已停止运行"
        if self.installed[key].approval:
            self._disarm(key)
        self._stop_chain(key)

    def simulate(self, name, **payload):
        """Test harness only. No provider, track, account or transport object crosses the boundary."""
        if not self.catalog.dev or not self.catalog.dev.test_root or not name.startswith("test."):
            raise HostError("需要隔离测试环境")
        if len(payload) > 64 or any(type(v) not in (str, int, float, bool, type(None))
                                    or (type(v) is float and not isfinite(v)) for v in payload.values()):
            raise HostError("事件只支持有限的标量")
        event = Event(name, MappingProxyType(payload))
        for key in tuple(self.active):
            self._deliver(key, event)
        self._sync_links()

    def invoke(self, route):
        if self.registry is not None:
            self._reconcile()
        owner, _, key = route.partition("/")
        if owner not in self.active:
            return ""
        ctx = self.active[owner].context
        ctx.requested = None
        if key.startswith("settings/"):
            action = ctx.options.get(key[9:], (None, None, None))[2]
        else:
            menu = ctx.menus.get(key)
            action = menu.action if menu and menu.enabled else None
        try:
            result = action() if action else None
            if self.registry is not None:
                self._reconcile()
            return text(result, 240) if result is not None else ""
        except BaseException:
            self._callback_failure(owner)
            self._sync_links()
            return "扩展操作失败，已停止运行"

    def project_activity(self):
        if self.registry is not None:
            self._reconcile()
        problem = ""
        for key, session in tuple(self.active.items()):
            if self.active.get(key) is not session:
                continue
            ctx = session.context
            try:
                if ctx._services is not None:
                    ctx._services._project()
                if ctx.activity:
                    problem = ctx.activity.project() or problem
            except Exception:
                self._callback_failure(key)
                self._sync_links()
                raise HostError("扩展无法更新记录，已停止运行") from None
        return problem

    def notice_action(self, token, verb):
        if self.registry is not None:
            self._reconcile()
        if verb not in ("open", "displayed", "dismiss") or not token:
            return ""
        for owner, session in self.active.items():
            ctx = session.context
            banner = ctx.banner
            if not banner or banner[0]["token"] != token or banner[1] not in ctx.menus:
                continue
            if verb != "displayed":
                ctx.banner = None
            try:
                if verb == "open":
                    banner[2]()
                    return owner
                if verb == "displayed":
                    banner[3]()
            except Exception:
                self._callback_failure(owner)
                self._sync_links()
                raise HostError("扩展提示已失效") from None
            return ""
        return ""

    def operate(self, key, verb):
        self.start()
        operations = {"install": self.install, "enable": self.enable, "disable": self.disable,
                      "uninstall": self.uninstall}
        if verb not in operations or not valid_id(key):
            raise HostError("扩展操作无效")
        operations[verb](key)

    def close(self):
        if self._closed:
            return
        self._closed = True
        self.files.cancel()
        self._shutdown_limit = monotonic() + .5
        for key in reversed(tuple(self.active)):
            self._stop(key)
