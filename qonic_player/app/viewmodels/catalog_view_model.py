"""Session-only browser. Deliberately has no controller, repository or file commands."""

from __future__ import annotations

from dataclasses import dataclass, replace
from time import monotonic

from PySide6.QtCore import QObject, Property, QTimer, QUrl, Signal, Slot
from PySide6.QtGui import QDesktopServices

from qonic_player.app.services.catalog_runtime import CatalogPolicy, CatalogRuntime
from qonic_player.app.services.online_spec import (
    PLAYBACK_ERRORS, delivery_details, delivery_message,
)
from qonic_player.domain.media.catalog import (
    CatalogIssue, CatalogItem, CatalogPage, CatalogQuery, Kind, MediaCheck, PAGE_SIZE, SearchOutcome,
)
from qonic_player.domain.media.provider import Capability, ResolutionError


_LABELS = {Kind.TRACK: "歌曲", Kind.ARTIST: "艺术家", Kind.PLAYLIST: "歌单", Kind.ALBUM: "专辑"}
_ERRORS = {
    **PLAYBACK_ERRORS,
    ResolutionError.ADDRESS: "来源地址未通过核验",
    ResolutionError.MISSING: "缺少录音或权限信息",
    ResolutionError.SIZE: "超出缓冲范围",
    ResolutionError.SERVICE_UNAVAILABLE: "来源暂时拒绝请求或服务不可用，请稍后重试",
    ResolutionError.TIMEOUT: "请求超时，请稍后重试",
    ResolutionError.NETWORK: "连接失败，请检查网络后重试",
    ResolutionError.UNAVAILABLE: "来源暂不可用或结果超出读取限制",
    ResolutionError.DENIED: "当前来源未允许此操作",
    ResolutionError.INVALID_MEDIA: "来源返回的数据无法确认",
    ResolutionError.QUALITY: "当前没有通过核验的音质",
    ResolutionError.TRIAL: "仅提供试听或受试听限制",
    ResolutionError.INTEGRITY: "音源完整性校验失败",
    ResolutionError.CANCELLED: "已取消请求",
}


def _catalog_message(result):
    if isinstance(result, CatalogIssue) and result.stage is None:
        result = result.reason
    if not isinstance(result, CatalogIssue):
        return _ERRORS.get(result, "当前来源不可用")
    step = {"search": _LABELS[result.kind] + "搜索", "details": "歌曲详情查询",
            "privileges": "歌曲权限查询"}[result.stage]
    if result.status is not None:
        step += f"（{'HTTP ' if result.transport else '来源码 '}{result.status}）"
    if result.status in (405, 429) or (
            result.status is None and result.reason == ResolutionError.SERVICE_UNAVAILABLE):
        return step + "暂缓，30 秒后可重试"
    if result.reason == ResolutionError.DENIED:
        return step + "被来源拒绝"
    if result.fault == "json":
        return step + "的响应无法解析，请稍后重试"
    if result.fault == "shape":
        return step + "返回的数据结构无法确认"
    if result.fault == "limit":
        return step + "的响应超出读取限制"
    if result.reason == ResolutionError.INVALID_MEDIA:
        return step + "返回的数据无法确认"
    if result.reason in (ResolutionError.NETWORK, ResolutionError.TIMEOUT):
        return step + "未完成，" + _ERRORS[result.reason]
    return step + "暂未完成，请稍后重试"


@dataclass
class _View:
    query: CatalogQuery
    page: CatalogPage | None = None
    selected: int = -1
    scroll: float = 0
    grid_scroll: float = 0
    message: str = ""
    # A single fallback while a remote page is pending, never a history of pages.
    previous: _View | None = None
    started: float = 0
    playlist_filter: tuple | None = None

    @property
    def page_size(self):
        return self.query.page_size

    @property
    def rows(self):
        if not self.page:
            return ()
        if not self.page.complete:
            if self.query.mode == "mixed" and (featured := self.featured_artist):
                return (featured,) + tuple(row for row in self.page.items if row is not featured)
            return self.page.items
        start = self.query.offset
        return self.page.items[start:start + self.page_size]

    @property
    def featured_artist(self):
        if self.query.mode != "mixed" or not self.page:
            return None
        text = self.query.text.strip().casefold()
        return next((item for item in self.page.items if item.key.kind == Kind.ARTIST
                     and any(text and text in name.casefold()
                             for name in (item.title, *getattr(item, "aliases", ())))), None)


def _account_check(item):
    return bool(item and item.recording and item.recording.scope and item.checkable)


def _credits(item):
    return getattr(item, "credits", ()) or getattr(item, "artist_links", ())


def _project(item: CatalogItem) -> dict:
    minutes, seconds = divmod(item.seconds, 60)
    return dict(artistLinks=[name for _, name in _credits(item)],
                aliases=" / ".join(getattr(item, "aliases", ())), albumCount=getattr(item, "album_count", None),
                hasAlbum=bool(item.album_key and item.album),
                reason=getattr(item, "reason_label", "仅目录"),
                recordingKey=item.recording.queue_id if item.recording else "",
                title=item.title, artist=item.artist, album=item.album,
                duration=f"{minutes}:{seconds:02d}" if item.seconds else "—",
                count=item.count, kind=item.key.kind.value, checkable=item.checkable)


def _playback_message(host):
    if not host or not host.message:
        return ""
    title = " ".join(getattr(host, "message_title", "").split())
    if len(title) > 26:
        title = title[:25] + "…"
    return f"《{title}》{host.message}" if title else host.message


class CatalogViewModel(QObject):
    managed = False
    quality_names = {}
    navigation_items = ()
    changed = Signal()
    rowsChanged = Signal()
    lookupChanged = Signal()
    searchFinished = Signal(object)
    publicRequested = Signal()
    previewRequested = Signal(object)
    previewWindowRequested = Signal(str, object)
    activityChanged = Signal()
    artistSearchRequested = Signal(str)

    def __init__(self, runtime: CatalogRuntime, source: str, parent=None):
        super().__init__(parent)
        self._runtime = runtime
        self._retired = None
        self._online = None
        self._account = self._likes = self._edits = None
        self._playlist = self._personal_list = self._quick_list = self._quick_picks = None
        self._artist = None
        self._history = None
        self._windows = {}
        self._disposed = False
        self._notice = QTimer(self, interval=5000, singleShot=True)
        self._notice.timeout.connect(self._expire_notice)
        self._last_notice = None
        self._source = source
        self._policy = runtime.policy(source) if source else CatalogPolicy("", "", frozenset(), frozenset(), search=False)
        self._music_sources = self._source_spec = None
        self._views: dict[str, list[_View]] = {}
        self._visible = self._personal = False
        self._preview_scope = ""
        self._lookup: _View | None = None
        self._pending = None
        self._active_search = None
        self._search_scope = 0
        self._check_message = ""
        self._reset()
        runtime.finished.connect(self._received)
        runtime.bindingChanged.connect(self._binding_changed)

    @Property(QObject, constant=True)
    def musicSources(self):
        return self._music_sources

    @Property("QVariantMap", notify=changed)
    def features(self):
        spec = self._source_spec
        platform = self.managed
        return dict(kinds=sorted(k.value for k in self._policy.kinds),
                    search=self._policy.search, mixed="mixed" in self._policy.modes,
                    account=bool(self._account), requiresAccount=False,
                    playback=spec.playback if spec else bool(self._online and self._source),
                    seek=spec.seek if spec else platform, quality=platform,
                    discovery="recommend" in self._policy.modes, favorites=bool(self._likes),
                    playlists=Kind.PLAYLIST in self._policy.kinds, writes=bool(self._edits),
                    lyrics=spec.lyrics if spec else platform, artwork=spec.artwork if spec else platform,
                    refresh=platform, analysis=platform)

    @Property("QVariantList", notify=changed)
    def searchCategories(self):
        if not self._policy.search:
            return []
        mixed = [dict(key="mixed", label="综合")] if "mixed" in self._policy.modes else []
        return mixed + [dict(key=k.value, label="歌手" if k == Kind.ARTIST else _LABELS[k])
                        for k in Kind if k in self._policy.kinds]

    def _can_search(self, category):
        return any(row["key"] == category for row in self.searchCategories)

    def bind_source(self, online, settings, spec):
        # Share playback only. Never construct a second login, edit queue or settings writer.
        self._online, self._settings, self._source_spec = online, settings, spec
        online.changed.connect(self._playback_changed)

    def bind_online(self, online, settings):
        self._online = online
        self._settings = settings
        self.rowsChanged.connect(self._preview)
        online.changed.connect(self._playback_changed)

    @Slot()
    def _expire_notice(self):
        if not self._disposed:
            self.changed.emit()

    @Slot()
    def _playback_changed(self):
        if self._disposed:
            return
        host = self._online
        notice = (getattr(host, "intent", 0), host.message)
        if host.pending or getattr(host, "loading_slot", "") or not host.message:
            self._notice.stop()
            self._last_notice = None
        elif notice != self._last_notice:
            self._last_notice = notice
            self._notice.start()
        self.changed.emit()
        self.activityChanged.emit()

    @Property(QObject, constant=True)
    def likes(self):
        return self._likes

    @Property(QObject, constant=True)
    def edits(self):
        return self._edits

    @Property(QObject, constant=True)
    def playlist(self):
        return self._playlist

    @Property(QObject, constant=True)
    def personalPlaylist(self):
        return self._personal_list

    @Property(QObject, constant=True)
    def quickPlaylist(self):
        return self._quick_list

    @Property(QObject, constant=True)
    def quickPicks(self):
        return self._quick_picks

    @Property(QObject, constant=True)
    def quickHistory(self):
        return self._history

    @Property(QObject, constant=True)
    def artist(self):
        return self._artist

    @Property("QVariantMap", notify=activityChanged)
    def activity(self):
        host = self._online
        if not host:
            return {}
        waiting = getattr(host, "loading_slot", "")
        if host.pending:
            waiting = host.pending[1].track_id
        pcm = getattr(host, "awaiting_pcm", False) and host.controller.current_track
        return dict(waiting=waiting, starting=pcm.track_id if pcm else "",
                    outcomes=dict(getattr(host, "row_outcomes", {})))

    @Property("QVariantMap", notify=changed)
    def qualityState(self):
        return self._quality_state()

    def _quality_state(self):
        # The public catalog only needs feedback for its own audition.
        host = self._online
        return dict(intent=getattr(host, "intent", 0), deliveryNote=getattr(host, "delivery_note", ""),
                    busy=bool(host and host.pending), message=host.message if host else "")

    @Slot(bool)
    def personalVisible(self, personal):
        self._personal = personal
        if personal and self._account:
            self._account.ensureShelves()
        if self._account:
            self._account.changed.emit()
        self._resume_recommendations()
        self._preview()

    def _resume_recommendations(self):
        if (not self._personal and self._section == "recommend" and self._visible
                and not self._pending and not self._view.page and not self._view.message
                and self._recommendation_scope()):
            self._load()

    @Slot(str, int, int)
    def showCoverWindow(self, owner, first, count):
        if owner not in ("catalog", "grid", "lookup", "artistCard"):
            return
        if not self._windows and owner != "catalog":
            self.previewRequested.emit(())
        self._windows[owner] = max(0, first), max(0, count)
        self._preview_window(owner)

    def _preview_window(self, owner):
        from ..services.session_resources import cover_window
        view = self._lookup if owner == "lookup" else self._view
        items = ()
        if view and self.enabled and (owner == "lookup" or (self._visible and not self._personal)):
            items = cover_window(view.rows, *self._windows[owner])
        self.previewWindowRequested.emit(owner, items)

    def _preview(self):
        if self._windows:
            for owner in self._windows:
                self._preview_window(owner)
            return
        limit = PAGE_SIZE
        if self._lookup and self.enabled:
            items = self._lookup.rows
        elif not self._visible or not self.enabled:
            items = ()
        elif self._personal and self._account:
            limit = self._account.page_size
            items = tuple(row.item for row in self._account.page if row.item)
        else:
            items = self._view.rows
            limit = self._view.page_size
        self.previewRequested.emit(tuple(it for it in items[:min(PAGE_SIZE, limit)] if getattr(it, "thumbnail_url", "")))

    @Property(QObject, constant=True)
    def account(self):
        return self._account

    @Property(str, notify=changed)
    def sourceId(self):
        return self._source

    @Slot(str)
    def chooseSource(self, source):
        if not self._runtime.registered(source) or source == self._source:
            return
        self.cancel()
        if self._account:
            self._account.cancel()
        self._source = source
        self._policy = self._runtime.policy(source)
        self._reset()
        if self.enabled:
            self._load()
        self._notify()

    @Slot()
    def cancelPlaybackRequest(self):
        if self._online:
            self._online.cancel()

    def _playable(self, item):
        return item

    @Slot(bool)
    def playSelected(self, append_only):
        item = self._playable(self.selected_item)
        if not (self._online and self._visible and self.enabled and item and item.checkable):
            return
        rows = tuple(item if row is self.selected_item else self._playable(row) for row in self._view.rows)
        self.play_items(item, rows, append_only)

    def play_items(self, item, rows, append_only):
        from qonic_player.settings.preferences import DoubleClickPolicy
        controller = self._online.controller
        track = self._online.track(item)
        if append_only:
            return bool(controller.add_tracks([track]))
        elif self._settings.double_click_policy is DoubleClickPolicy.ADD_TO_QUEUE_AND_PLAY:
            return self.enqueue_and_play(track)
        else:
            context = [self._online.track(row) for row in rows if row.checkable]
            return controller.play_from_collection(context, track.track_id)

    def enqueue_and_play(self, track):
        # Online appends never pre-load the first item. Keep the live queue,
        # including any edits made while the chosen track is being resolved.
        controller = self._online.controller
        controller.add_tracks([track])
        for i, queued in enumerate(controller.queue_snapshot.tracks):
            if queued.track_id == track.track_id:
                controller.play_queue_index(i)
                return True
        return False

    def collection_intent(self):
        """Do not let a delayed playlist replace a newer transport request."""
        host = self._online
        if not host:
            return None
        controller = host.controller
        current = controller.current_track
        return host.intent, controller.transport_intent_generation, current.track_id if current else None

    def play_collection(self, items, append_only):
        # Explicit collection actions are independent of the double-click preference.
        host = self._online
        if not (host and self._visible and self._personal and self.enabled and items):
            return -1
        try:
            tracks = [host.track(item) for item in items]
        except ValueError:
            return -1
        if append_only:
            return len(host.controller.add_tracks(tracks))
        return len(tracks) if host.controller.play_from_collection(tracks, tracks[0].track_id) else -1

    def _reset(self):
        if self._artist:
            self._artist.dismiss()
        if self._playlist:
            self._playlist.close()
        self._active_search = None
        self.cancelLookup()
        self._search_scope += 1
        self._views.clear()
        self._categories = ()
        self._pending_scope = ""
        self._section = Kind.TRACK
        self._views[self._section] = [_View(CatalogQuery(Kind.TRACK))]
        self._check_message = ""

    def _binding_changed(self, source):
        if self._disposed:
            return
        if self._online and source in self._online.sources:
            self._online.disable(source)
        if self._account and source == self._source:
            self._account.logout()
        if source == self._source:
            self._pending = None
            self._policy = self._runtime.policy(source)
            self._reset()
            self._notify()

    @property
    def _stack(self):
        return self._views[self._section]

    @property
    def _view(self):
        return self._stack[-1]

    @property
    def _awaiting_search(self):
        query = self._view.query
        return (not query.text and not query.parent and query.mode in ("", "mixed")
                and not self._source_spec and (query.kind == Kind.ARTIST or self.managed))

    def _recommendation_scope(self):
        return ""

    @property
    def selected_item(self):
        view = self._view
        return view.rows[view.selected] if 0 <= view.selected < len(view.rows) else None

    def _notify(self):
        self.changed.emit()
        self.rowsChanged.emit()

    @Property(str, notify=changed)
    def sourceName(self):
        return self._policy.name

    @Property("QVariantList", notify=changed)
    def notices(self):
        return [label for label, _ in self._policy.notices]

    @Slot(int)
    def openNotice(self, index):
        if 0 <= index < len(self._policy.notices):
            url = QUrl(self._policy.notices[index][1])
            if url.scheme() == "https":
                QDesktopServices.openUrl(url)

    @Property(bool, notify=changed)
    def enabled(self):
        return (not self._disposed and (self._retired is None or not self._retired.is_set())
                and self._runtime.enabled(self._source))

    @Property("QVariantList", notify=changed)
    def sections(self):
        caps = self._runtime.capabilities(self._source)
        return [dict(key=k.value, label=_LABELS[k], icon=icon)
                for k, icon in ((Kind.TRACK, "player"), (Kind.ARTIST, "artists"),
                                (Kind.ALBUM, "albums"), (Kind.PLAYLIST, "playlists"))
                if k in self._policy.kinds and (k != Kind.PLAYLIST or Capability.PLAYLIST_READ in caps)
                and (k != Kind.ALBUM or self._source_spec)
                and not (self.managed and k == Kind.ARTIST)]

    @Property("QVariantList", notify=changed)
    def navigation(self):
        if not self.navigation_items:
            return self.sections
        return [dict(key=key, label=label, icon=icon) for key, label, icon in self.navigation_items]

    @Property(str, notify=changed)
    def section(self):
        return str(self._section)

    @Property("QVariantList", notify=rowsChanged)
    def rows(self):
        return self._project_rows(self._view.rows)

    def _project_rows(self, rows):
        result = []
        for item in rows:
            target = self._playable(item)
            result.append(dict(_project(target), previewKey=item.preview_key, accountCheck=_account_check(target)))
        return result

    def _is_playlist(self):
        parent = self._view.query.parent
        return bool(self._playlist and self.managed and parent and parent.key.kind == Kind.PLAYLIST)

    @Property("QVariantMap", notify=changed)
    def state(self):
        v, item = self._view, self.selected_item
        candidate = self._playable(item)
        query, parent = v.query, v.query.parent
        artist = parent is not None and parent.key.kind == Kind.ARTIST
        portal = self.section if self.section in ("recommend", "featured") else "search"
        title = {"search": "搜索", "recommend": "推荐", "featured": "精选"}.get(self.section, _LABELS[query.kind])
        total = (len(v.page.items) if v.page and v.page.complete else v.page.total if v.page else None)
        return dict(
            title=parent.title if parent else "热门歌单" if query.mode == "popular" else title,
            portal=portal, mode=query.mode,
            artistCard=bool(v.featured_artist),
            category="mixed" if query.mode == "mixed" else query.kind.value,
            categories=list(self._categories), partial=bool(v.page and v.page.partial),
            partialMessage=_catalog_message(v.page.issue) if v.page and v.page.issue else "",
            needsLogin=portal == "recommend" and not self._recommendation_scope(),
            query=query.text, kind=query.kind.value, nested=len(self._stack) > 1, playlist=self._is_playlist(),
            artistTabs=artist and Kind.ALBUM in self._policy.kinds,
            loading=isinstance(self._pending, CatalogQuery),
            online=bool(self._online and (not self._source_spec or self._source_spec.playback)),
            resolving=bool(self._online and
                (self._online.pending or getattr(self._online, "loading_slot", ""))),
            playbackMessage=_playback_message(self._online) if self._online and (
                self._online.pending or getattr(self._online, "loading_slot", "") or self._notice.isActive()) else "",
            checking=isinstance(self._pending, CatalogItem),
            error=v.message, checkMessage=self._check_message,
            selected=v.selected, selection=dict(_project(candidate), previewKey=item.preview_key) if candidate else {},
            accountCheck=_account_check(candidate),
            supportsCheck=self._policy.media_check,
            canCheck=bool(candidate and candidate.checkable and self._policy.media_check),
            page=query.offset // v.page_size + 1, start=query.offset,
            pageCount=(total + v.page_size - 1) // v.page_size if total is not None else None,
            more=bool(v.page and query.offset + v.page_size <= 10000 and (v.page.has_more or
                      (v.page.complete and query.offset + v.page_size < len(v.page.items)))),
            prompt=self._awaiting_search, scroll=v.scroll, gridScroll=v.grid_scroll,
        )

    def _initial_page(self):
        if (not self._disposed and self._visible and self.enabled and not self._pending
                and self._view.page is None and not self._view.message):
            self._load()

    @Slot(bool)
    def setVisible(self, visible: bool):
        self._visible = visible
        if visible and self._source_spec:
            # Moving the popup to the library calls openLookup in this same
            # event. Give it the in-flight request before starting a directory.
            if self._lookup:
                QTimer.singleShot(0, self, self._initial_page)
            else:
                self._initial_page()
        if visible and self._is_playlist() and not self._playlist.index:
            self._open_playlist()
        self._preview()
        if visible and self._account:
            self._account.ensure_avatar()
            if self._personal:
                self._account.ensureShelves()
            elif self._likes:
                self._account.ensureQuickShelves()
            self._account.changed.emit()
            if self._section == "recommend":
                self._resume_recommendations()
                self.changed.emit()
        if not visible:
            if self._account:
                self._account.cancel()
            self.cancel()
            self._check_message = ""
            self.changed.emit()

    @Slot(bool)
    def setEnabled(self, enable: bool):
        if self._source_spec:
            return
        if not enable:
            self._runtime.disable(self._source)
        elif self._visible and not self.enabled:
            if self._runtime.enable(self._source):
                if self._online:
                    self._online.enable(self._source)
                self._load()
            else:
                self._view.message = "当前来源不可用"
                self.changed.emit()

    def _page_failed(self, message):
        if self._view.previous is not None:
            self._stack[-1] = self._view.previous
        self._view.message = message
        self._notify()

    @Slot()
    def cancel(self):
        if self._pending is None:
            return
        self._runtime.cancel()
        target, self._pending = self._pending, None
        if isinstance(target, CatalogQuery):
            self._cancel_search()
            self._page_failed("已取消请求")
        else:
            self._check_message = "已取消检查"
            self.changed.emit()
        self._start_lookup()

    @Slot(float)
    def rememberScroll(self, position):
        self._view.scroll = max(0, position)

    @Slot(float)
    def rememberGridScroll(self, position):
        if self._section in ("recommend", "featured") and not self._view.query.parent:
            self._view.grid_scroll = max(0, position)

    def _section_query(self, section):
        if section in {row["key"] for row in self.sections}:
            return CatalogQuery(Kind(section))
        if section in {row["key"] for row in self.navigation}:
            return (CatalogQuery(Kind.TRACK, mode="mixed") if section == "search"
                    else CatalogQuery(Kind.PLAYLIST, mode=section))
        return None

    def _visit(self, section, resume):
        query = self._section_query(section)
        if not self.enabled or not self._visible or not query:
            return
        # The compact panels have their own track/playlist stacks. Never reset
        # the full browser's query, position or nested detail while switching.
        if resume and section == self.section:
            return
        if self._is_playlist():
            self._view.playlist_filter = self._playlist.filtered_place()
        self.cancel()
        if not resume or not self._personal:
            self.publicRequested.emit()
        self._section = section
        stack = self._views.setdefault(section, [_View(query)])
        if not resume:
            del stack[1:]
        self._show()

    @Slot(str)
    def resumeSection(self, section):
        self._visit(section, True)

    @Slot()
    def quickFeatured(self):
        if (self.enabled and self._visible and self.managed and self._awaiting_search
                and self.section in ("track", "playlist")):
            self._stack.append(_View(CatalogQuery(Kind.PLAYLIST, mode="popular")))
            self._load()

    @Slot(result=bool)
    def enableForLookup(self):
        # Explicit, session-only opt-in from the popup. Do not visit or reset the library.
        if self._source_spec:
            return self.enabled and self._policy.search
        if not self.managed:
            return False
        if not self.enabled:
            if not self._runtime.enable(self._source):
                return False
            if self._online:
                self._online.enable(self._source)
            self.changed.emit()
        return True

    @Property("QVariantMap", notify=lookupChanged)
    def lookupResults(self):
        view = self._lookup
        if not view:
            return {}
        next_offset = view.query.offset + PAGE_SIZE
        more = bool(view.page and next_offset <= 10000 and
                    (view.page.has_more or (view.page.complete and next_offset < len(view.page.items))))
        return dict(query=view.query.text, page=view.query.offset // PAGE_SIZE,
                    category=view.query.mode or view.query.kind.value, artistCard=bool(view.featured_artist),
                    loading=view.page is None and not view.message, error=view.message,
                    rows=self._project_rows(view.rows), more=more)

    @Slot()
    def cancelLookup(self):
        view, self._lookup = self._lookup, None
        if view is not None:
            if self._pending is None and view.page is None and not view.message:
                self._runtime.cancel()
                self._search_finished(view, "top", ResolutionError.CANCELLED)
            self.lookupChanged.emit()
            self._preview()

    @Slot(str, int)
    def lookupTracks(self, text, page):
        self.lookupCategory(text, page, "track")

    @Slot(str, int, str)
    def lookupCategory(self, text, page, category):
        self.cancelLookup()
        if (not self.enabled or not text.strip() or not 0 <= page * PAGE_SIZE <= 10000
                or not self._can_search(category) or (category == "mixed" and page)):
            return
        self._lookup = _View(CatalogQuery(Kind.TRACK if category == "mixed" else Kind(category),
                             text.strip()[:96], offset=page * PAGE_SIZE, mode="mixed" if category == "mixed" else ""))
        self.lookupChanged.emit()
        self._start_lookup()
        if self._likes and category in ("mixed", "track", "playlist"):
            self._account.ensureQuickShelves()

    def _start_lookup(self):
        # Preserve an in-flight library page or eligibility check. Both views share one dispatcher.
        view = self._lookup
        if self._pending is None and view and view.page is None and not view.message and self.enabled:
            view.started = monotonic()
            params = {"timeout": 30} if view.query.mode == "mixed" else {}
            self._runtime.request(self._source, view.query, **params)

    @Slot(str, str, int, int, bool)
    def openLookup(self, text, category, selected, first, detail):
        """Transfer a completed or in-flight popup query without a second search."""
        text = text.strip()[:96]
        if not self.enabled or not text or not self._can_search(category):
            return
        view = self._lookup
        if not view or view.query.text != text or (view.query.mode or view.query.kind.value) != category:
            self.cancelLookup()
            query = CatalogQuery(Kind.TRACK if category == "mixed" else Kind(category),
                                 text, mode="mixed" if category == "mixed" else "")
            view = _View(query)
        else:
            self._lookup = None
        self.cancel()
        if self._is_playlist():
            self._view.playlist_filter = self._playlist.filtered_place()
        self.publicRequested.emit()
        self._section = category if self._source_spec else "search"
        self._views[self._section] = [view]
        view.selected = selected if 0 <= selected < len(view.rows) else -1
        view.scroll = min(max(0, first), max(0, len(view.rows) - 1)) * (76 if category == "artist" else 56)
        self.lookupChanged.emit()
        if view.page is not None or view.message:
            self._notify()
            if detail and self.selected_item and self.selected_item.key.kind != Kind.TRACK:
                self._detail(self.selected_item)
        elif view.started:
            self._pending = view.query
            self._active_search = (view, "library")
            self._notify()
        else:
            self._load()

    @Slot(int, int)
    def lookupArtist(self, index, credit):
        if not self._lookup or not self.enabled or not 0 <= index < len(self._lookup.rows):
            return
        item = self._lookup.rows[index]
        if item.key.kind == Kind.ARTIST:
            self._detail(item)
        else:
            self.visit_credit(item, credit)

    @Slot(int, bool, result=bool)
    def playLookup(self, index, append_only):
        if not self._lookup or not self.enabled or not self._online:
            return False
        rows = tuple(self._playable(row) for row in self._lookup.rows)
        if not 0 <= index < len(rows) or not rows[index].checkable:
            return False
        return self.play_items(rows[index], rows, append_only)

    @Slot(str)
    def navigate(self, section):
        self._visit(section, False)

    @Slot(str)
    def search(self, text):
        query = self._view.query
        if (query.parent or not self.enabled or not self._visible or not self._policy.search
                or query.mode not in ("", "mixed")):
            return
        updated = replace(query, text=text.strip()[:96], offset=0)
        if self._pending == updated:
            return
        if updated == query and self._view.page:
            self.refresh()
            return
        self._stack[-1] = _View(updated)
        self._load()

    @Slot(str, str)
    def searchCategory(self, category, text):
        if (not self.enabled or not self._visible or not self._can_search(category)
                or self._view.query.parent or self._section in ("recommend", "featured")):
            return
        kind = Kind.TRACK if category == "mixed" else Kind(category)
        query = CatalogQuery(kind, text.strip()[:96], mode="mixed" if category == "mixed" else "")
        if self._section == "search" and self._view.query == query:
            return
        self._section = category if self._source_spec else "search"
        self._views[self._section] = [_View(query)]
        self._load()

    @Slot(str, str)
    def featured(self, mode, category):
        if (not self.enabled or not self._visible or self._section != "featured" or self._view.query.parent
                or mode not in ("popular", "featured") or (category and category not in self._categories)):
            return
        text = category if mode == "featured" else ""
        self._stack[-1] = _View(CatalogQuery(Kind.PLAYLIST, text, mode=mode))
        self._load()

    def _detail(self, item):
        if self._artist and item.key.provider == self._source and item.key.kind == Kind.ARTIST:
            self._artist.open(item)
            return
        if len(self._stack) >= 12:
            del self._stack[1]
        mode = "recommend" if getattr(item, "viewer_scope", "") else ""
        self._stack.append(_View(CatalogQuery(Kind.TRACK, parent=item, mode=mode)))
        self._load()

    def visit_credit(self, item, credit):
        if not item or not self.enabled or item.key.provider != self._source:
            return
        links = _credits(item)
        if not 0 <= credit < len(links):
            return
        key, name = links[credit]
        if key and name and key.provider == self._source and key.kind == Kind.ARTIST:
            self._detail(CatalogItem(key, name))
        elif name:
            self.artistSearchRequested.emit(name)

    def visit_album(self, item):
        if self._artist and item and item.recording and item.key.provider == self._source:
            self._artist.open_album(item)
        elif self._source_spec and item and item.album_key and item.album and item.key.provider == self._source:
            self._detail(CatalogItem(item.album_key, item.album))

    def _linked_track(self, view, index, key):
        if self.enabled and view and 0 <= index < len(view.rows):
            item = self._playable(view.rows[index])
            if item.recording and item.recording.queue_id == key:
                return item
        return None

    @Slot(int, str, int)
    def rowArtist(self, index, key, credit):
        if self._visible:
            self.visit_credit(self._linked_track(self._view, index, key), credit)

    @Slot(int, str)
    def rowAlbum(self, index, key):
        if self._visible:
            self.visit_album(self._linked_track(self._view, index, key))

    @Slot(int, str)
    def lookupAlbum(self, index, key):
        self.visit_album(self._linked_track(self._lookup, index, key))

    @Slot(str, int)
    def trackArtist(self, key, credit):
        if self._online:
            self.visit_credit(self._online.item_for(key), credit)

    @Slot(str)
    def trackAlbum(self, key):
        if self._online:
            self.visit_album(self._online.item_for(key))

    @Slot(int, str, int)
    def openRelated(self, index, kind, artist_index):
        if not self.enabled or not self._visible or index != self._view.selected:
            return
        item = self.selected_item
        if not item or not item.recording:
            return
        if kind == "artist":
            self.visit_credit(item, artist_index)
            return
        if kind != "album" or not item.album_key:
            return
        if self._artist:
            self.visit_album(item)
        elif item.album and item.album_key.provider == self._source:
            self.cancel()
            self._detail(CatalogItem(item.album_key, item.album))

    @Slot(int)
    def select(self, index):
        if not self.enabled or not self._visible or not 0 <= index < len(self._view.rows):
            return
        self.cancel()
        self._view.selected = index
        self._view.message = ""
        item = self.selected_item
        self._check_message = ""
        if item.key.kind == Kind.TRACK:
            self.changed.emit()
        else:
            self._detail(item)

    @Slot(bool)
    def artistTab(self, albums):
        parent = self._view.query.parent
        if not self.enabled or not self._visible or not parent or parent.key.kind != Kind.ARTIST:
            return
        self._stack[-1] = _View(CatalogQuery(Kind.ALBUM if albums else Kind.TRACK, parent=parent))
        self._load()

    @Slot()
    def back(self):
        if len(self._stack) > 1:
            self.cancel()
            self._stack.pop()
            self._show()

    def _show(self):
        self._check_message = ""
        if self._is_playlist():
            self._open_playlist()
            self._notify()
        elif self._view.page is None:
            self._load()
        else:
            self._notify()

    @Slot(int)
    def turnPage(self, step):
        v = self._view
        if (not self.enabled or not self._visible or step not in (-1, 1)
                or isinstance(self._pending, CatalogQuery)
                or (step == 1 and not self.state["more"]) or (step == -1 and not v.query.offset)):
            return
        self.cancel()
        new = replace(v.query, offset=v.query.offset + step * v.page_size)
        if v.page and v.page.complete:
            self._stack[-1] = _View(new, page=v.page)
        else:
            self._stack[-1] = _View(new, previous=v if v.page else None)
        self._show()

    @Slot()
    def refresh(self):
        if self.enabled and self._visible:
            if self._is_playlist():
                self._playlist.refresh()
                return
            if (self.managed and self._view.page and not self._view.query.parent
                    and self._view.query.mode in ("", "mixed")):
                self._stack[-1] = _View(self._view.query, previous=self._view)
            elif self._view.page and self._view.page.complete:
                self._view.query = replace(self._view.query, offset=0)
            self._load()

    def _reserve_library_request(self):
        # Keep completed and queued popup searches independent. Only an active
        # popup request loses the shared worker to a new explicit library action.
        view = self._lookup
        if self._pending is None and view and view.page is None and not view.message:
            self._search_finished(view, "top", ResolutionError.CANCELLED)
            self._lookup = _View(replace(view.query), message="搜索已中断，请重新提交")
            self.lookupChanged.emit()

    def _cancel_search(self):
        active, self._active_search = self._active_search, None
        if active:
            self._search_finished(*active, ResolutionError.CANCELLED)

    def _load(self):
        self._cancel_search()
        self._check_message = ""
        view = self._view
        view.selected, view.scroll, view.grid_scroll, view.page, view.message = -1, 0, 0, None, ""
        if self.enabled and self._visible and not self._awaiting_search:
            if self._is_playlist():
                self._open_playlist()
                self._notify()
                return
            # Refresh can repeat an equal query. Keep the receiver's identity
            # check independent of the runtime's dispatch serial.
            params = {}
            self._pending_scope = ""
            if view.query.mode == "recommend":
                self._pending_scope = self._recommendation_scope()
                if not self._pending_scope:
                    if self._pending is not None:
                        self._runtime.cancel()
                        self._pending = None
                        self._start_lookup()
                    self._notify()
                    return
                params["scoped_browse"] = self._recommendations()
                params["timeout"] = 35
            elif view.query.mode == "mixed":
                params["timeout"] = 30
            self._reserve_library_request()
            self._pending = replace(view.query)
            view.started = monotonic()
            if view.query.text and not view.query.parent and view.query.mode in ("", "mixed"):
                self._active_search = (_View(self._pending, started=view.started),
                                       "library" if self._section == "search" else "quick")
            self._runtime.request(self._source, self._pending, **params)
        elif self._pending is not None:
            self._runtime.cancel()
            self._pending = None
            self._start_lookup()
        self._notify()

    @Slot()
    def checkSelected(self):
        item = self._playable(self.selected_item)
        if self.enabled and self._visible and self._pending is None and self.state["canCheck"]:
            self._reserve_library_request()
            params = {}
            if item.recording.scope:
                adapter = self._online.sources[item.key.provider][0].delivery(item)
                params["scoped_check"] = getattr(adapter, "check", None)
            if hasattr(item, "requested"):
                level = getattr(self._online, "default_quality", "standard")
                item = item.for_delivery(level) if hasattr(item, "for_delivery") else replace(item, requested=level)
            self._pending = item
            self._check_message = ""
            self._runtime.request(self._source, item, timeout=20, **params)
            self.changed.emit()

    def _search_finished(self, view, surface, result):
        query = view.query
        if query.parent or not query.text or query.mode not in ("", "mixed"):
            return
        page = result if isinstance(result, CatalogPage) else None
        self.searchFinished.emit(SearchOutcome(
            source=self._source, surface=surface, category=query.mode or query.kind.value,
            page=1 + query.offset // query.page_size, started=view.started,
            finished=monotonic(),
            count=len(page.items) if page else None, partial=bool(page and page.partial),
            issue=page.issue if page else result, match_key=hash((self._search_scope, query))))

    def _received(self, target, result):
        if self._lookup and target is self._lookup.query and self.enabled:
            self._search_finished(self._lookup, "top", result)
            if isinstance(result, CatalogPage):
                self._lookup.page = result
            else:
                self._lookup.message = _catalog_message(result)
            self.lookupChanged.emit()
            self._preview()
            return
        if not self._visible or not self.enabled or self._pending is not target:
            return
        self._pending = None
        self._active_search = None
        if isinstance(target, CatalogItem):
            report = getattr(target, "report", None)
            if isinstance(result, MediaCheck):
                name = self.quality_names.get(result.quality, "")
                self._check_message = ("已确认音源分段 · " + (name + "音质 · " if name else "") + "未开始播放")
            else:
                self._check_message = (delivery_message(result, report)
                                       or _ERRORS.get(result, "音源暂不可用"))
            if report and report.last and report.last.differences:
                self._check_message += "\n" + delivery_details(report)
            self.changed.emit()
        else:
            self._search_finished(self._view, "library" if self._section == "search" else "quick", result)
            if target.mode == "recommend" and self._pending_scope != self._recommendation_scope():
                self._views["recommend"] = [_View(CatalogQuery(Kind.PLAYLIST, mode="recommend"))]
                self._notify()
            elif isinstance(result, CatalogPage) and target.mode == "recommend" and any(
                    (row.recording.scope[:32] if row.recording else getattr(row, "viewer_scope", ""))
                    != self._pending_scope for row in result.items):
                self._page_failed(_ERRORS[ResolutionError.DENIED])
            elif isinstance(result, CatalogPage):
                if target.mode == "featured" and result.categories:
                    self._categories = result.categories
                self._view.page = result
                self._view.previous = None
                self._notify()
            else:
                self._page_failed(_catalog_message(result))
        self._start_lookup()

    def dispose(self):
        if self._disposed:
            return
        self._disposed = True
        if self._music_sources and self._music_sources.host is self:
            self._music_sources.close()
        self._notice.stop()
        self.cancelLookup()
        self._visible = False
        self._preview()
        if self._history:
            self._history.dispose()
        if self._account:
            self._account.dispose()
        if self._artist:
            self._artist.dispose()
        self._runtime.close()
        self._reset()
