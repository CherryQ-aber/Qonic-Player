from __future__ import annotations

from dataclasses import asdict
import sqlite3

from PySide6.QtCore import Property, QCoreApplication, QObject, QTimer, QUrl, Signal, Slot

from qonic_player.app.viewmodels.shortcut_view_model import ShortcutViewModel
from qonic_player.library import resources
from qonic_player.playback.events import PlaybackTrackLoaded
from qonic_player.settings.preferences import (
    CloseBehavior,
    DoubleClickPolicy,
    SpectrumStyle,
    Material,
    VisualPreset,
)
from qonic_player.settings.schema import (
    AETHER, ECHO, ECHO_RANGES, FILAMENT_SETTINGS, LIBRARY_SIDEBAR_LIMIT, NEXUS,
    INTERFACE_APPEARANCES, RAVE, RAVE_RANGES,
)
from qonic_player.settings.service import SettingsService
from qonic_player.runtime import layout
from qonic_player.settings.rhythm_engine import RhythmEngineConfig, RhythmStartupSelection, resolve_startup


_VISUAL_ENUMS = {
    "visualPreset": VisualPreset,
    "spectrumStyle": SpectrumStyle,
}
_ENVIRONMENT_KEYS = ("kind", "composition", "palette", "brightness", "response", "speed",
                     "primary", "secondary")
_SLIDER_KEYS = {"coreSize", *ECHO_RANGES, *RAVE_RANGES,
                *(FILAMENT_SETTINGS.keys() - {"nexusPalette", "aetherPalette"}),
                "brightness", "response", "speed", "primary", "secondary"}


def _visual_value(key, raw):
    try:
        if key in _VISUAL_ENUMS:
            return _VISUAL_ENUMS[key](raw).value
        if key == "coreSize" and not isinstance(raw, bool):
            return SettingsService.normalize_core_size(raw)
        if key in ("showCoreArtwork", "coreRhythm") and isinstance(raw, bool):
            return raw
        if key in ECHO:
            return SettingsService.normalize_echo(key, raw)
        if key in RAVE:
            return SettingsService.normalize_rave(key, raw)
        if key in FILAMENT_SETTINGS:
            return SettingsService.normalize_filament(key, raw)
        if key in _ENVIRONMENT_KEYS:
            return SettingsService._environment_value(key, raw)
    except (TypeError, ValueError, OverflowError):
        return None
    return None


class SettingsViewModel(QObject):
    """QML adapter for application settings; QML never writes persistence."""

    interfaceAppearanceChanged = Signal()
    barTintChanged = Signal()
    accentColorChanged = Signal()
    playlistGridChanged = Signal()
    catalogGridsChanged = Signal()
    librarySidebarWidthChanged = Signal()
    closeBehaviorChanged = Signal()
    miniPlayerStyleChanged = Signal()
    doubleClickPolicyChanged = Signal()
    coreSizeChanged = Signal()
    showCoreArtworkChanged = Signal()
    coreRhythmChanged = Signal()
    frequencyRipplesChanged = Signal()
    spectrumStyleChanged = Signal()
    environmentChanged = Signal()
    lyricScaleChanged = Signal()
    lyricReturnSecondsChanged = Signal()
    startupPreviewRequested = Signal()
    materialChanged = Signal()
    visualPresetChanged = Signal()
    visualChoiceCommitted = Signal(str)
    nexusChanged = Signal()
    aetherChanged = Signal()
    echoChanged = Signal()
    raveChanged = Signal()
    rhythmConfigChanged = Signal()
    songAppearanceChanged = Signal()
    songScopeChanged = Signal()
    globalAppearanceChanged = Signal()

    def __init__(
        self,
        settings: SettingsService,
        parent: QObject | None = None,
    ) -> None:
        super().__init__(parent)
        self._settings = settings
        self._shortcuts = ShortcutViewModel(settings, self)
        self._controller = self._repository = self._library = None
        self._owner = self._song_title = self._song_error = ""
        self._song_scope = False
        self._overrides = {}
        self._saved_overrides = {}
        self._song_save = QTimer(self)
        self._song_save.setSingleShot(True)
        self._song_save.setInterval(250)
        self._song_save.timeout.connect(self._flush_song)
        self._stage_override: str | None = None
        self._echo_lyrics_override: bool | None = None
        self._rave_lyrics_override: bool | None = None
        self._previous_stage = "center"
        self._core_size = settings.core_size
        self._size_pending = False
        self._size_save = QTimer(self)
        self._size_save.setSingleShot(True)
        self._size_save.setInterval(250)
        self._size_save.timeout.connect(self._save_core_size)
        self._rhythm_config = (RhythmEngineConfig() if layout.packaged
                               else resolve_startup(settings.rhythm_engine_config, {}).config)
        # Standalone adapters have no selected runtime provider.
        self._rhythm_selection = RhythmStartupSelection(self._rhythm_config, "inactive")

    def initialize_rhythm_selection(self, selection: RhythmStartupSelection) -> None:
        self._rhythm_config = selection.config
        self._rhythm_selection = selection
        self.rhythmConfigChanged.emit()

    @Property(bool, constant=True)
    def bundledRhythm(self):
        return layout.packaged

    @Property("QVariantMap", notify=rhythmConfigChanged)
    def rhythmConfig(self):
        return asdict(self._rhythm_config)

    @Property(str, notify=rhythmConfigChanged)
    def rhythmActiveEngine(self):
        return self._rhythm_selection.active_engine

    @Property(str, notify=rhythmConfigChanged)
    def rhythmRuntimeText(self):
        return self._rhythm_selection.text

    @Property(str, notify=rhythmConfigChanged)
    def rhythmStartupWarning(self):
        return self._rhythm_selection.warning

    @Slot(QUrl, result=str)
    def rhythmLocalPath(self, url):
        return url.toLocalFile()

    @Slot(str, str, str, result=str)
    def saveRhythmConfig(self, engine, interpreter, checkpoint):
        try:
            config = RhythmEngineConfig(engine, interpreter.strip(), checkpoint.strip()).validated()
        except ValueError as error:
            return str(error)
        if not self._settings.save_rhythm_engine_config(config):
            return "保存失败，请检查设置存储权限"
        self._rhythm_config = config
        self.rhythmConfigChanged.emit()
        return ""

    @Property(str, notify=closeBehaviorChanged)
    def closeBehavior(self) -> str:  # noqa: N802
        return self._settings.close_behavior.value

    @Property(str, notify=doubleClickPolicyChanged)
    def doubleClickPolicy(self) -> str:  # noqa: N802
        return self._settings.double_click_policy.value

    @Property(QObject, constant=True)
    def shortcuts(self):
        return self._shortcuts

    @Property(int, notify=coreSizeChanged)
    def coreSize(self) -> int:
        return self._overrides.get("coreSize", self._core_size)

    @Slot(int, result=bool)
    def setCoreSize(self, percent: int) -> bool:
        value = self._settings.normalize_core_size(percent)
        if value == self._core_size:
            return False
        self._core_size = value
        self._size_pending = True
        if QCoreApplication.instance() is not None:
            self._size_save.start()
        self.globalAppearanceChanged.emit()
        self.coreSizeChanged.emit()
        return True

    def _save_core_size(self) -> None:
        self._settings.core_size = self._core_size
        self._size_pending = not self._settings.flush()

    @Property(bool, notify=showCoreArtworkChanged)
    def showCoreArtwork(self) -> bool:  # noqa: N802
        return self._overrides.get("showCoreArtwork", self._settings.show_core_artwork)

    @Property(bool, notify=coreRhythmChanged)
    def coreRhythm(self) -> bool:
        return self._overrides.get("coreRhythm", self._settings.core_rhythm)

    @Slot(bool, result=bool)
    def setCoreRhythm(self, enabled: bool) -> bool:
        if enabled == self._settings.core_rhythm:
            return False
        persisted = self._settings.save_core_rhythm(enabled)
        self.globalAppearanceChanged.emit()
        self.coreRhythmChanged.emit()
        return persisted

    @Property(bool, notify=frequencyRipplesChanged)
    def frequencyRipples(self) -> bool:
        return self._settings.frequency_ripples

    @Slot(bool, result=bool)
    def setFrequencyRipples(self, enabled: bool) -> bool:
        if enabled == self.frequencyRipples:
            return False
        persisted = self._settings.save_frequency_ripples(enabled)
        self.frequencyRipplesChanged.emit()
        return persisted

    @Property(str, notify=spectrumStyleChanged)
    def spectrumStyle(self) -> str:  # noqa: N802
        return self._overrides.get("spectrumStyle", self._settings.spectrum_style.value)

    @Property(str, notify=miniPlayerStyleChanged)
    def miniPlayerStyle(self) -> str:
        return self._settings.mini_player_style

    @Slot(str, result=bool)
    def setMiniPlayerStyle(self, value: str) -> bool:
        before = self.miniPlayerStyle
        persisted = self._settings.save_mini_player_style(value)
        if before != self.miniPlayerStyle:
            self.miniPlayerStyleChanged.emit()
        return persisted

    @Slot(str, result=bool)
    def setCloseBehavior(self, value: str) -> bool:  # noqa: N802
        try:
            normalized = CloseBehavior(value.strip().lower())
        except (AttributeError, ValueError):
            return False
        if normalized is self._settings.close_behavior:
            return False
        self._settings.close_behavior = normalized
        persisted = self._settings.flush()
        self.closeBehaviorChanged.emit()
        return persisted

    @Slot(str, result=bool)
    def setDoubleClickPolicy(self, value: str) -> bool:  # noqa: N802
        try:
            normalized = DoubleClickPolicy(value.strip().lower())
        except (AttributeError, ValueError):
            return False
        if normalized is self._settings.double_click_policy:
            return False
        self._settings.double_click_policy = normalized
        persisted = self._settings.flush()
        self.doubleClickPolicyChanged.emit()
        return persisted

    @Property("QVariantList", constant=True)
    def interfaceAppearances(self):
        return [{"key": key, "title": title} for key, title in INTERFACE_APPEARANCES.items()]

    @Property(str, notify=interfaceAppearanceChanged)
    def interfaceAppearance(self) -> str:
        return self._settings.interface_appearance

    @Slot(str, result=bool)
    def setInterfaceAppearance(self, value: str) -> bool:
        previous = self.interfaceAppearance
        persisted = self._settings.save_interface_appearance(value)
        if previous != self.interfaceAppearance:
            self.interfaceAppearanceChanged.emit()
        return persisted

    @Property(str, notify=barTintChanged)
    def barTint(self) -> str:
        return self._settings.bar_tint

    @Slot(str, result=bool)
    def setBarTint(self, value: str) -> bool:
        previous = self.barTint
        persisted = self._settings.save_bar_tint(value)
        if previous != self.barTint:
            self.barTintChanged.emit()
        return persisted

    @Property(str, notify=accentColorChanged)
    def accentColor(self) -> str:
        return self._settings.accent_color

    @Slot(str, result=bool)
    def setAccentColor(self, value: str) -> bool:
        previous = self.accentColor
        persisted = self._settings.save_accent_color(value)
        if previous != self.accentColor:
            self.accentColorChanged.emit()
        return persisted

    @Property(bool, notify=playlistGridChanged)
    def playlistGrid(self) -> bool:  # noqa: N802
        return self._settings.playlist_grid

    @Slot(bool, result=bool)
    def setPlaylistGrid(self, value: bool) -> bool:  # noqa: N802
        if value == self.playlistGrid:
            return False
        self._settings.playlist_grid = value
        persisted = self._settings.flush()
        self.playlistGridChanged.emit()
        return persisted

    @Property(int, constant=True)
    def librarySidebarLimit(self) -> int:  # noqa: N802
        return LIBRARY_SIDEBAR_LIMIT

    @Property("QVariantMap", notify=catalogGridsChanged)
    def catalogGrids(self):  # noqa: N802
        return self._settings.catalog_grids

    @Slot(str, bool, result=bool)
    def setCatalogGrid(self, section: str, value: bool) -> bool:  # noqa: N802
        previous = self.catalogGrids
        persisted = self._settings.save_catalog_grid(section, value)
        if self.catalogGrids != previous:
            self.catalogGridsChanged.emit()
        return persisted

    @Property(int, notify=librarySidebarWidthChanged)
    def librarySidebarWidth(self) -> int:  # noqa: N802
        return self._settings.library_sidebar_width

    @Slot(int, result=bool)
    def setLibrarySidebarWidth(self, value: int) -> bool:  # noqa: N802
        previous = self.librarySidebarWidth
        persisted = self._settings.save_library_sidebar_width(value)
        if previous != self.librarySidebarWidth:
            self.librarySidebarWidthChanged.emit()
        return persisted

    @Slot(bool, result=bool)
    def setShowCoreArtwork(self, value: bool) -> bool:  # noqa: N802
        normalized = bool(value)
        if normalized == self._settings.show_core_artwork:
            return False
        self._settings.show_core_artwork = normalized
        persisted = self._settings.flush()
        self.globalAppearanceChanged.emit()
        self.showCoreArtworkChanged.emit()
        return persisted

    @Slot(str, result=bool)
    def setSpectrumStyle(self, value: str) -> bool:  # noqa: N802
        try:
            normalized = SpectrumStyle(value.strip().lower())
        except (AttributeError, ValueError):
            return False
        if normalized is self._settings.spectrum_style:
            return False
        self._settings.spectrum_style = normalized
        persisted = self._settings.flush()
        self.globalAppearanceChanged.emit()
        self.spectrumStyleChanged.emit()
        return persisted

    @Property("QVariantMap", notify=echoChanged)
    def echo(self):
        values = self._settings.echo
        values.update((k, self._overrides[k]) for k in ECHO if k in self._overrides)
        return values

    @Property(bool, notify=echoChanged)
    def echoLyricsVisible(self):
        if self._echo_lyrics_override is not None:
            return self._echo_lyrics_override
        return self.echo["echoLyrics"]

    @Slot(str, "QVariant", result=bool)
    def setEcho(self, key, raw):
        if not self._settings.set_echo(key, raw):
            return False
        if key == "echoLyrics":
            self._echo_lyrics_override = None
        self.globalAppearanceChanged.emit()
        if key not in self._overrides or key == "echoLyrics":
            self.echoChanged.emit()
        persisted = key in ECHO_RANGES or self._settings.flush()
        if persisted and key == "echoStyle" and key not in self._overrides and self.visualPreset == "echo":
            self.visualChoiceCommitted.emit(key)
        return persisted

    @Slot(bool, result=bool)
    def resetEcho(self, song):
        if song:
            return self._edit_song({k: v for k, v in self._overrides.items() if k not in ECHO}, "echo")
        if not all(self._settings.set_echo(k, v.default) for k, v in ECHO.items()):
            return False
        self._echo_lyrics_override = None
        self.globalAppearanceChanged.emit()
        self.echoChanged.emit()
        return self._settings.flush()

    @Property("QVariantMap", notify=raveChanged)
    def rave(self):
        values = self._settings.rave
        values.update((k, self._overrides[k]) for k in RAVE if k in self._overrides)
        return values

    @Property(bool, notify=raveChanged)
    def raveLyricsVisible(self):
        if self._rave_lyrics_override is not None:
            return self._rave_lyrics_override
        return self.rave["raveLyrics"]

    @Slot(str, "QVariant", result=bool)
    def setRave(self, key, raw):
        if not self._settings.set_rave(key, raw):
            return False
        if key == "raveLyrics":
            self._rave_lyrics_override = None
        self.globalAppearanceChanged.emit()
        if key not in self._overrides or key == "raveLyrics":
            self.raveChanged.emit()
        persisted = key in RAVE_RANGES or self._settings.flush()
        if persisted and key == "raveScene" and key not in self._overrides and self.visualPreset == "rave":
            self.visualChoiceCommitted.emit(key)
        return persisted

    @Slot(bool, result=bool)
    def resetRave(self, song):
        if song:
            return self._edit_song({k: v for k, v in self._overrides.items() if k not in RAVE}, "rave")
        if not all(self._settings.set_rave(k, v.default) for k, v in RAVE.items()):
            return False
        self._rave_lyrics_override = None
        self.globalAppearanceChanged.emit()
        self.raveChanged.emit()
        return self._settings.flush()

    @Property("QVariantMap", notify=nexusChanged)
    def nexus(self):
        values = self._settings.nexus
        values.update((k, self._overrides[k]) for k in NEXUS if k in self._overrides)
        return values

    @Property("QVariantMap", notify=aetherChanged)
    def aether(self):
        values = self._settings.aether
        values.update((k, self._overrides[k]) for k in AETHER if k in self._overrides)
        return values

    @Slot(str, "QVariant", result=bool)
    def setNexus(self, key, raw):
        return key in NEXUS and self._set_filament(key, raw, self.nexusChanged)

    @Slot(str, "QVariant", result=bool)
    def setAether(self, key, raw):
        return key in AETHER and self._set_filament(key, raw, self.aetherChanged)

    def _set_filament(self, key, raw, signal):
        if not self._settings.set_filament(key, raw):
            return False
        self.globalAppearanceChanged.emit()
        if key not in self._overrides:
            signal.emit()
        return key in _SLIDER_KEYS or self._settings.flush()

    @Slot(bool, result=bool)
    def resetNexus(self, song):
        return self._reset_filament(NEXUS, "nexus", self.nexusChanged, song)

    @Slot(bool, result=bool)
    def resetAether(self, song):
        return self._reset_filament(AETHER, "aether", self.aetherChanged, song)

    def _reset_filament(self, definitions, name, signal, song):
        if song:
            return self._edit_song({k: v for k, v in self._overrides.items() if k not in definitions}, name)
        for key, setting in definitions.items():
            self._settings.set_filament(key, setting.default)
        self.globalAppearanceChanged.emit()
        signal.emit()
        return self._settings.flush()

    @Property(int, notify=lyricScaleChanged)
    def lyricScale(self) -> int:
        return self._settings.lyric_scale

    @Slot(int, result=bool)
    def setLyricScale(self, value: int) -> bool:
        previous = self.lyricScale
        persisted = self._settings.save_lyric_scale(value)
        if previous != self.lyricScale:
            self.lyricScaleChanged.emit()
        return persisted

    @Property(int, notify=lyricReturnSecondsChanged)
    def lyricReturnSeconds(self) -> int:
        return self._settings.lyric_return_seconds

    @Slot(int, result=bool)
    def setLyricReturnSeconds(self, value: int) -> bool:
        previous = self.lyricReturnSeconds
        persisted = self._settings.save_lyric_return_seconds(value)
        if previous != self.lyricReturnSeconds:
            self.lyricReturnSecondsChanged.emit()
        return persisted

    @Property("QVariantMap", notify=environmentChanged)
    def environment(self) -> dict[str, str | int]:
        options = self._settings.environment_for_kind(self._overrides.get("kind"))
        options.update((k, self._overrides[k]) for k in _ENVIRONMENT_KEYS if k in self._overrides)
        if self._stage_override is not None:
            options = {**options, "composition": self._stage_override}
        return options

    @Slot(str, result="QVariantMap")
    def environmentDefaults(self, kind: str) -> dict[str, str | int]:
        return self._settings.environment_defaults(kind)

    @Property(str, notify=environmentChanged)
    def temporaryComposition(self) -> str:
        # The transport toggles the live stage without writing either editing scope.
        return self._stage_override or ""

    @Slot()
    def toggleLyricStage(self) -> None:
        if self.visualPreset == "rave":
            target = not self.raveLyricsVisible
            self._rave_lyrics_override = None if target == self.rave["raveLyrics"] else target
            self.raveChanged.emit()
            return
        if self.visualPreset == "echo":
            # The transport never overwrites the saved layout of either stage.
            target = not self.echoLyricsVisible
            self._echo_lyrics_override = None if target == self.echo["echoLyrics"] else target
            self.echoChanged.emit()
            return
        current = str(self.environment["composition"])
        if current in ("lyrics", "panorama"):
            target = self._previous_stage
        else:
            self._previous_stage = current
            target = "panorama"
        stored = self._overrides.get("composition", self._settings.environment["composition"])
        self._stage_override = None if target == stored else target
        self.environmentChanged.emit()

    @Slot(str, "QVariant", result=bool)
    def setEnvironment(self, key: str, value: object) -> bool:
        if key == "composition":
            previous = str(self.environment["composition"])
            if self._stage_override is not None and value == self._settings.environment[key]:
                self._stage_override = None
                self.environmentChanged.emit()
                return True
        if not self._settings.set_environment(key, value):
            return False
        if key == "composition":
            if previous not in ("lyrics", "panorama"):
                self._previous_stage = previous
            self._stage_override = None
        # Let QSettings coalesce slider changes as it does for volume.
        persisted = key in {"brightness", "response", "primary", "secondary", "speed", "hold"} or self._settings.flush()
        self.globalAppearanceChanged.emit()
        self.environmentChanged.emit()
        if persisted and key == "kind" and key not in self._overrides and self.visualPreset not in ("echo", "rave"):
            self.visualChoiceCommitted.emit(key)
        return persisted

    @Property(str, notify=materialChanged)
    def material(self) -> str:
        return self._settings.material.value

    @Slot(str, result=bool)
    def setMaterial(self, value: str) -> bool:
        try:
            normalized = Material(value.strip().lower())
        except (AttributeError, ValueError):
            return False
        if normalized is self._settings.material:
            return False
        self._settings.material = normalized
        persisted = self._settings.flush()
        self.materialChanged.emit()
        return persisted

    @Property(str, notify=visualPresetChanged)
    def visualPreset(self) -> str:
        return self._overrides.get("visualPreset", self._settings.visual_preset.value)

    @Slot(str, result=bool)
    def setVisualPreset(self, value: str) -> bool:
        try:
            normalized = VisualPreset(value.strip().lower())
        except (AttributeError, ValueError):
            return False
        if normalized is self._settings.visual_preset:
            return False
        self._settings.visual_preset = normalized
        persisted = self._settings.flush()
        self.globalAppearanceChanged.emit()
        self.visualPresetChanged.emit()
        if persisted and "visualPreset" not in self._overrides:
            self.visualChoiceCommitted.emit("visualPreset")
        return persisted

    def bind_song_appearance(self, repository, controller, library_view_model):
        self._repository, self._controller, self._library = repository, controller, library_view_model
        controller.add_listener(self._on_playback_event)
        library_view_model.libraryChanged.connect(self._refresh_song)
        self._refresh_song()

    def _on_playback_event(self, event):
        if isinstance(event, PlaybackTrackLoaded):
            self._refresh_song()

    def _refresh_song(self):
        # Flush the old owner's pending gesture before taking the new snapshot.
        self._flush_song()
        track = self._controller.current_track
        error = ""
        try:
            record = resources.get(self._repository, track.track_id) if track else {}
        except sqlite3.Error:
            record = {}
            error = "无法读取本曲外观"
        values = {}
        visual = record.get("visual", {})
        # Old full Echo saves copied the shared switch. Partial edits may hold
        # an intentional override for another theme, which must survive a round trip.
        legacy_echo_snapshot = (
            visual.get("visualPreset") == "echo" and "echoCoreRhythm" not in visual
            and {"echoStyle", "echoLyrics", "echoRipples", "echoImpactEnabled"} <= visual.keys()
        )
        for key, raw in visual.items():
            # Map retired choices on read without rewriting the song library.
            if key == "visualPreset" and raw in ("classic", "horizon"):
                raw = VisualPreset.PULSE.value
            elif key == "spectrumStyle" and raw == "horizon":
                raw = SpectrumStyle.ORBIT.value
            elif key == "coreRhythm" and legacy_echo_snapshot:
                continue
            value = _visual_value(key, raw)
            if value is not None:
                values[key] = value
        # Old track overrides used zero to disable the Aether response.
        old = visual.get("aetherResponse")
        if "aetherScatter" not in visual and not isinstance(old, bool) and old in (0, "0"):
            values["aetherScatter"] = 0
        owner = record.get("owner", "")
        title = track.title if track else ""
        changed = owner != self._owner
        if not changed and title == self._song_title and values == self._overrides and not error:
            return
        self._owner, self._song_title, self._song_error = owner, title, error
        self._saved_overrides = values
        self._publish_song(values, reset_stage=changed and (
            "composition" in values or "composition" in self._overrides))

    def _publish_song(self, values, reset_stage=False, reset_echo=False, reset_rave=False):
        previous = self._overrides
        self._overrides = values
        if reset_stage:
            self._stage_override = None
            self._previous_stage = "center"
        self.songAppearanceChanged.emit()
        if any(previous.get(k) != values.get(k) for k in NEXUS):
            self.nexusChanged.emit()
        if any(previous.get(k) != values.get(k) for k in AETHER):
            self.aetherChanged.emit()
        if reset_echo or any(previous.get(k) != values.get(k) for k in ECHO):
            if reset_echo or previous.get("echoLyrics") != values.get("echoLyrics"):
                self._echo_lyrics_override = None
            self.echoChanged.emit()
        if reset_rave or any(previous.get(k) != values.get(k) for k in RAVE):
            if reset_rave or previous.get("raveLyrics") != values.get("raveLyrics"):
                self._rave_lyrics_override = None
            self.raveChanged.emit()
        for key in (*_VISUAL_ENUMS, "coreSize", "showCoreArtwork", "coreRhythm"):
            if previous.get(key) != values.get(key):
                getattr(self, key + "Changed").emit()
        if reset_stage or any(previous.get(k) != values.get(k) for k in _ENVIRONMENT_KEYS):
            self.environmentChanged.emit()

    def _flush_song(self):
        self._song_save.stop()
        if self._overrides == self._saved_overrides:
            return True
        try:
            resources.save_visual(self._repository, self._owner, self._overrides)
        except (ValueError, sqlite3.Error):
            self._song_error = "保存失败，已恢复本曲原有外观"
            self._publish_song(self._saved_overrides)
            return False
        self._saved_overrides = self._overrides
        return True

    def _edit_song(self, values, key=""):
        if not self._owner:
            return False
        self._song_error = ""
        self._publish_song(values, reset_stage=not key or key == "composition",
                           reset_echo=key in ("", "echo", "echoLyrics"),
                           reset_rave=key in ("", "rave", "raveLyrics"))
        if key in _SLIDER_KEYS and QCoreApplication.instance() is not None:
            self._song_save.start()
            return True
        return self._flush_song()

    @Property("QVariantMap", notify=globalAppearanceChanged)
    def globalAppearance(self):
        # Editors always display the selected scope, even while the stage has overrides.
        return dict(visualPreset=self._settings.visual_preset.value,
                    showCoreArtwork=self._settings.show_core_artwork, coreRhythm=self._settings.core_rhythm,
                    spectrumStyle=self._settings.spectrum_style.value,
                    coreSize=self._core_size, environment=self._settings.environment,
                    nexus=self._settings.nexus, aether=self._settings.aether, echo=self._settings.echo,
                    rave=self._settings.rave)

    @Property(bool, notify=songScopeChanged)
    def songScope(self):
        return self._song_scope

    @Slot(bool)
    def setSongScope(self, enabled):
        if self._song_scope != enabled:
            self._song_scope = enabled
            self.songScopeChanged.emit()

    @Property(bool, notify=songAppearanceChanged)
    def songAppearanceAvailable(self):
        return bool(self._owner)

    @Property(str, notify=songAppearanceChanged)
    def songAppearanceTitle(self):
        return self._song_title

    @Property(str, notify=songAppearanceChanged)
    def songAppearanceError(self):
        return self._song_error

    @Property(int, notify=songAppearanceChanged)
    def songOverrideCount(self):
        return len(self._overrides)

    @Property("QStringList", notify=songAppearanceChanged)
    def songOverrideKeys(self):
        return list(self._overrides)

    @Slot(str, "QVariant", result=bool)
    def setSongValue(self, key, raw):
        value = _visual_value(key, raw)
        if value is None:
            return False
        if key in NEXUS and self.visualPreset != "nexus":
            return False
        if key in AETHER and self.visualPreset != "aether":
            return False
        if key in ECHO and self.visualPreset != "echo":
            return False
        if key in RAVE and self.visualPreset != "rave":
            return False
        if key == "coreSize" and self.visualPreset in ("osu", "echo", "rave"):
            return False
        changed = value != self._overrides.get(key)
        saved = self._edit_song({**self._overrides, key: value}, key)
        if saved and changed and key in ("visualPreset", "echoStyle", "raveScene", "kind"):
            self.visualChoiceCommitted.emit(key)
        return saved

    @Slot(str, result=bool)
    def resetSongValue(self, key):
        if key not in self._overrides:
            return False
        return self._edit_song({k: v for k, v in self._overrides.items() if k != key}, key)

    @Slot(result=bool)
    def clearSongAppearance(self):
        return self._edit_song({})

    @Slot(result=bool)
    def saveSongAppearance(self):
        # Capture explicit effects only. Material, startup and notifications stay global.
        if self.visualPreset == "rave":
            return self._edit_song({
                **self._overrides, **self.rave, "visualPreset": "rave",
                "coreRhythm": self.coreRhythm, "raveLyrics": self.raveLyricsVisible,
            }, "rave")
        if self.visualPreset == "echo":
            return self._edit_song({
                **self._overrides, **self.echo, "visualPreset": "echo",
                "showCoreArtwork": self.showCoreArtwork,
                "echoLyrics": self.echoLyricsVisible,
            }, "echo")
        env = self.environment
        values = {key: value for key, value in self._overrides.items()
                  if key in FILAMENT_SETTINGS or key in ECHO or key in RAVE}
        if self.visualPreset == "nexus":
            values.update(self.nexus)
        elif self.visualPreset == "aether":
            values.update(self.aether)
        values.update(kind=env["kind"], composition=env["composition"])
        if env["kind"] != "static":
            values.update((key, env[key]) for key in ("palette", "brightness", "response", "speed"))
            if env["palette"] == "custom":
                values.update(primary=env["primary"], secondary=env["secondary"])
        values.update(visualPreset=self.visualPreset, showCoreArtwork=self.showCoreArtwork,
                      coreRhythm=self.coreRhythm, spectrumStyle=self.spectrumStyle)
        if self.visualPreset != "osu":
            values["coreSize"] = self.coreSize
        return self._edit_song(values)

    def dispose(self) -> None:
        self._flush_song()
        if self._controller is not None:
            self._controller.remove_listener(self._on_playback_event)
            self._library.libraryChanged.disconnect(self._refresh_song)
            self._controller = self._library = self._repository = None
        if self._size_pending:
            self._size_save.stop()
            self._save_core_size()
        else:
            self._settings.flush()
