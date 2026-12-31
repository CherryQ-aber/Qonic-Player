"""Lazy player-side bindings for consenting, capability-checked activity streams."""
from __future__ import annotations

from datetime import datetime
from functools import partial
from threading import Lock, Thread
from uuid import uuid4
from weakref import ref

from PySide6.QtCore import QByteArray, QBuffer, QIODevice, QObject, Qt, Signal, Slot
from PySide6.QtGui import QImageReader

from qonic_extension_api import Activity
from qonic_player.app.services import activity_media as media
from qonic_player.app.services.transport_activity import TransportActivity
from qonic_player.library.activity import measure, pin


class _Recording:
    """The GUI freezes a selection. First local stat/lookup runs on the delivery lane."""

    def __init__(self, repository, online, track, controller=None):
        self.controller = ref(controller) if controller is not None else None
        self.repository, self.track = repository, track
        self._lock = Lock()
        self.identity = None
        if not track.file_path:
            active = getattr(online, "active_item", None)
            if active and active.recording and active.recording.queue_id == track.track_id:
                item = active
            else:
                try:
                    item = online.item_for(track.track_id) if online else None
                except (LookupError, OSError, ValueError, RuntimeError):
                    item = None
            if item and item.recording and item.recording.queue_id == track.track_id:
                self.identity = media.online_identity(item, online._scope)
            if not self.identity:
                self.identity = media.Identity("u." + uuid4().hex)

    def proof(self):
        # Multiple authorized delivery lanes can resolve the same first event.
        with self._lock:
            if not self.identity:
                self.identity = media.identify(self.repository, self.track, "u." + uuid4().hex)
            return self.identity

    def describe(self, snapshot=None):
        return self.proof().describe(snapshot or self.track)


def _convert(kind, clock, artist, repository, data, snapshot=None, identity_scope="", binding=None):
    kind_data = dict(data)
    if callable(kind_data.get("count")):
        kind_data["count"] = kind_data["count"]()
    if "sample" in data:
        proof = artist.proof()
        source = media.opaque(identity_scope, data["sample"].generation,
                              artist.track.track_id, artist.track.file_path)
        if binding and artist.controller:
            kind_data["playback_id"] = binding.resolve(artist.controller, source, proof.physical)
        kind_data["object_id"] = ("u." + source if proof.key.startswith("u.") and identity_scope
                                  else proof.key)
    if kind in ("library.changed", "playlists.changed", "favorite.changed",
                "playlist.created", "playlist.deleted") and kind_data.get("count") is None:
        group = "library" if kind == "library.changed" else "favorites" if kind == "favorite.changed" else "playlists"
        with repository._connect() as db:
            db.execute("BEGIN")
            kind_data["count"] = measure(db, group)
    if kind == "library.changed":
        kind_data["count"], kind_data["available_favorites"] = kind_data["count"]
    with_media = kind_data.pop("with_media")
    description = artist.describe(snapshot) if artist and with_media else None
    return Activity(kind, *clock, media=description, **kind_data)


def _thumbnail(path):
    """A tiny re-encoded preview, not the source URL or an original file."""
    if not path:
        return ""
    reader = QImageReader(path)
    size = reader.size()
    if not size.isValid() or size.width() * size.height() > 16_777_216:
        return ""
    reader.setScaledSize(size.scaled(128, 128, Qt.KeepAspectRatio))
    image = reader.read()
    data = QByteArray()
    out = QBuffer(data)
    if not image.isNull() and out.open(QIODevice.WriteOnly) and image.save(out, "PNG"):
        return "data:image/png;base64," + bytes(data.toBase64()).decode("ascii")
    return ""


class PlayerActivity(QObject):
    _resolved = Signal(object)

    def __init__(self, model, controller, backend, library, settings, window):
        super().__init__(model)
        self.model, self.controller, self.library = model, controller, library
        self.settings, self.window = settings, window
        self.repo = library._service.repository
        self.transport = TransportActivity(controller, backend, self._transport)
        self.feeds = ()
        self._recording = self._generation = None
        self._chosen = self._visible = ""
        self._card = self._working = self._next = None
        self._watch_online = False
        self._closed = False
        self._resolved.connect(self._apply, Qt.QueuedConnection)

    def update(self, feeds):
        if feeds == self.feeds:
            return
        if self.feeds:
            self.transport.close()
            self.repo.membership_observer = None
            self.library.inventoryCommitted.disconnect(self._library)
            self.library.folderPlaylistFinished.disconnect(self._folders)
            self.settings.visualChoiceCommitted.disconnect(self._choice)
            self._recording = self._generation = None
            self._visible = self._chosen = ""
        self.feeds = tuple(x for x in feeds if x.live)
        if self.feeds:
            self.repo.membership_observer = self._membership
            self.library.inventoryCommitted.connect(self._library)
            self.library.folderPlaylistFinished.connect(self._folders)
            self.settings.visualChoiceCommitted.connect(self._choice)
            self.transport.start()
        self.model.observingChanged.emit()

    def close(self):
        if not self._closed:
            self._closed = True
            self.update(())
            self._watch_source(False)
            # The transport holds our bound callback. Break the cycle only after
            # its final flush, since a live feed replacement reuses the observer.
            self.transport = None
            self._working = self._next = self._card = None
            self.deleteLater()

    def _freeze(self, track):
        if track is None:
            return None
        generation = self.controller.current_source_generation
        if (not self._recording or generation != self._generation
                or self._recording.track.track_id != track.track_id
                or self._recording.track.file_path != track.file_path):
            self._recording = _Recording(self.repo, self.controller.online, track, self.controller)
            self._generation = generation
        return self._recording

    def _post(self, kind, track=None, **values):
        if not self.feeds or self._closed and not values.get("sample"):
            return
        sample = values.get("sample")
        if sample:
            clock = (sample.utc_ms, sample.utc_offset_minutes)
        else:
            now = datetime.now().astimezone()
            clock = (int(now.timestamp()*1000), int(now.utcoffset().total_seconds() // 60))
            track = self.transport.current()
        recording = self._freeze(track)
        for channel in self.feeds:
            if channel.live:
                source = partial(_convert, kind, clock, recording if channel.metadata or sample else None,
                                 self.repo, dict(values, with_media=channel.metadata),
                                 track if channel.metadata else None, channel.identity_scope, channel.binding)
                channel.submit(source, continuous=bool(sample and sample.action == "tick"), kind=kind)

    def _transport(self, track, sample):
        active = self._chosen if self._chosen in self._visible.split("|") else ""
        self._post("transport", track, sample=sample, theme=active)

    def _membership(self, kind, value, size, enabled):
        self._post(kind, object_id=media.opaque("local", value), count=size, enabled=enabled)

    def _library(self):
        self._post("library.changed", count=pin(self.repo, "library"))

    def _folders(self, result):
        if result.get("created"):
            self._post("playlists.changed", count=pin(self.repo, "playlists"))

    def _choice(self, key):
        if self._closed:
            return
        preset = self.settings.visualPreset
        if key == "kind" and preset in ("echo", "rave"):
            return
        selected = ("echo." + self.settings.echo["echoStyle"] if preset == "echo" else
                    "rave." + self.settings.rave["raveScene"] if preset == "rave" else
                    "ambient." + self.settings.environment["kind"] if key == "kind"
                    else "core." + preset)
        self.transport.flush()
        self._chosen = selected
        self._post("theme.selected", theme=selected)

    def visible(self, key):
        if self.feeds and key != self._visible:
            self.transport.flush()
            self._visible = key

    def resolve(self, card, play):
        """At most one lookup plus the newest pending selection. No implicit playback."""
        if card == self._card and not play:
            return
        self._card, self._next = card, None
        view = self.model._view
        self._watch_source(bool(card and card[2].source == "netease"))
        if not card:
            if view:
                view.bridge.media({}, "")
            return
        if not view or view.ticket.token != card[0]:
            return
        play = self.model._interaction if play else None
        if card[2].source == "netease":
            self._show(card, play, media.resolve_online(self.controller, card[2]), "")
            return
        if self._working:
            self._next = (card, play)
            return
        self._lookup(card, play)

    def _watch_source(self, watch):
        online = self.controller.online
        if not online or watch == self._watch_online:
            return
        for signal in (online.sourceDisabled, online.sessionEnded, online.changed):
            if watch:
                signal.connect(self._source_changed)
            else:
                signal.disconnect(self._source_changed)
        listen = self.controller.add_queue_listener if watch else self.controller.remove_queue_listener
        listen(self._queue_changed)
        self._watch_online = watch

    def _queue_changed(self, _snapshot):
        self._source_changed()

    @Slot()
    def _source_changed(self):
        card = self._card
        if not self._closed and card and card[2].source == "netease":
            self._show(card, None, media.resolve_online(self.controller, card[2]), "")

    def _lookup(self, card, play):
        self._working = card
        queue = self.controller.queue_snapshot.tracks
        service, completed = self.library._service, self._resolved.emit

        def work():
            track, cover = None, ""
            try:
                track, path = media.resolve_local(service, card[2], queue)
                cover = _thumbnail(path)
            except Exception:
                pass
            try:
                completed((card, play, track, cover))
            except RuntimeError:
                pass

        Thread(target=work, name="QonicMediaLookup", daemon=True).start()

    @Slot(object)
    def _apply(self, result):
        self._working = None
        self._show(*result)
        if not self._closed and self._next:
            item, self._next = self._next, None
            self._lookup(*item)

    def _show(self, card, play, track, cover):
        view = self.model._view
        if self._closed or self._card != card or not view or view.ticket.token != card[0]:
            return
        online = card[2].source == "netease"
        status = ""
        if not track:
            status = "当前来源或会话不可用" if online else "歌曲已移动、移除或暂时不可用"
        elif (play is not None and play == self.model._interaction
              and view.live and view.bridge.active and view.attached()):
            try:
                status = ("已请求播放" if media.replay(self.controller, track) else "暂时无法播放，请检查来源")
            except Exception:
                status = "暂时无法播放，请检查来源"
            # Playback may synchronously replace the selection or end a session.
            # Never publish the previous offer over the revocation callback.
            if (self._closed or self._card != card or self.model._view is not view
                    or view.ticket.token != card[0] or play != self.model._interaction):
                return
            if online:
                track = media.resolve_online(self.controller, card[2])
                if not track:
                    status = "当前来源或会话不可用"
        elif online:
            status = "播放时重新核验权限"
        captions = media.current_captions(self.controller, card[2], track) if track and online else {}
        view.bridge.media(dict(id=card[1], available=bool(track), note=status, artwork=bool(cover), **captions), cover)
