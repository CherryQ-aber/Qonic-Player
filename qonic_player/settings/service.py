from __future__ import annotations

import json
import math
import re
import logging

from PySide6.QtCore import QSettings

from qonic_player.errors.errors import SettingsError
from qonic_player.settings.schema import (
    ENVIRONMENT,
    ENVIRONMENT_CHOICES,
    ENVIRONMENT_PROFILE_DEFAULTS,
    ENVIRONMENT_PROFILE_KEYS,
    MINI_PLAYER,
    MINI_PLAYER_HEIGHT,
    MINI_PLAYER_STYLE,
    MINI_WINDOW_SIZES,
    MINI_PLAYER_WIDTH,
    MINI_PLAYER_X,
    MINI_PLAYER_Y,
    MINI_WINDOW_HEIGHT,
    MINI_WINDOW_WIDTH,
    MIN_WINDOW_HEIGHT,
    MIN_WINDOW_WIDTH,
    VOLUME,
    LAST_NONZERO_VOLUME,
    OUTPUT_DEVICE_ID,
    CLOSE_BEHAVIOR,
    SHORTCUT_BINDINGS,
    GLOBAL_SHORTCUTS,
    DOUBLE_CLICK_POLICY,
    INTERFACE_APPEARANCE, INTERFACE_APPEARANCES, LEGACY_LIBRARY_APPEARANCE_KEY,
    ACCENT_COLOR, BAR_TINT, BAR_TINTS,
    PLAYLIST_PAGE_SIZE, PLAYLIST_PAGE_SIZES,
    PLAYLIST_GRID, CATALOG_GRIDS, LIBRARY_SIDEBAR_WIDTH, LIBRARY_SIDEBAR_MIN, LIBRARY_SIDEBAR_LIMIT,
    CORE_SIZE, CORE_SIZE_MIN, CORE_SIZE_MAX,
    CORE_RHYTHM, SHOW_CORE_ARTWORK,
    FREQUENCY_RIPPLES,
    LYRIC_RETURN_SECONDS, LYRIC_RETURN_CHOICES,
    LYRIC_SCALE, LYRIC_SCALE_CHOICES,
    SPECTRUM_STYLE,
    ECHO, ECHO_RANGES, ECHO_STYLES, RAVE, RAVE_RANGES,
    AETHER, FILAMENT_SETTINGS, NEXUS,
    RHYTHM_ENGINE_CONFIG,
    MATERIAL,
    VISUAL_PRESET,
    WINDOW_HEIGHT,
    WINDOW_MAXIMIZED,
    WINDOW_SCREEN,
    WINDOW_WIDTH,
    WINDOW_X,
    WINDOW_Y,
)
from qonic_player.settings.preferences import (
    CloseBehavior,
    DoubleClickPolicy,
    SpectrumStyle,
    Material,
    VisualPreset,
)

LOGGER = logging.getLogger("qonic_player.settings")


class SettingsService:
    """Owns typed access to persistent Player settings."""

    def __init__(self, store: QSettings | None = None) -> None:
        self._store = store if store is not None else QSettings()

    def export_video_preferences(self, destination: QSettings) -> None:
        """Give the renderer a narrow snapshot of this session, never the desktop registry."""
        for key in self._store.allKeys():
            if key.partition("/")[0] in ("appearance", "environment", "lyrics", "analysis"):
                destination.setValue(key, self._store.value(key))
        destination.sync()
        if destination.status() != QSettings.NoError:
            raise OSError("Cannot prepare video preferences")

    @property
    def rhythm_engine_config(self) -> str:
        return self._read_str(RHYTHM_ENGINE_CONFIG.key, "")

    def save_rhythm_engine_config(self, config) -> bool:
        # The complete engine/path record is stored together, never half a pair.
        try:
            self._store.setValue(RHYTHM_ENGINE_CONFIG.key, config.validated().encode())
        except (RuntimeError, TypeError, ValueError):
            LOGGER.warning("Could not store rhythm engine configuration", exc_info=True)
            return False
        return self.flush()

    @property
    def window_width(self) -> int:
        return max(
            MIN_WINDOW_WIDTH,
            self._read_int(WINDOW_WIDTH.key, int(WINDOW_WIDTH.default)),
        )

    @property
    def window_height(self) -> int:
        return max(
            MIN_WINDOW_HEIGHT,
            self._read_int(WINDOW_HEIGHT.key, int(WINDOW_HEIGHT.default)),
        )

    @property
    def window_x(self) -> int:
        return self._read_int(WINDOW_X.key, int(WINDOW_X.default))

    @property
    def window_y(self) -> int:
        return self._read_int(WINDOW_Y.key, int(WINDOW_Y.default))

    @property
    def window_screen(self) -> str:
        return self._read_str(WINDOW_SCREEN.key, str(WINDOW_SCREEN.default))

    @property
    def window_maximized(self) -> bool:
        return self._read_bool(WINDOW_MAXIMIZED.key, bool(WINDOW_MAXIMIZED.default))

    @property
    def mini_player(self) -> bool:
        return self._read_bool(MINI_PLAYER.key, bool(MINI_PLAYER.default))

    @property
    def mini_player_style(self) -> str:
        default = str(MINI_PLAYER_STYLE.default)
        value = self._read_str(MINI_PLAYER_STYLE.key, default)
        return value if value in MINI_WINDOW_SIZES else default

    def save_mini_player_style(self, value: str) -> bool:
        if not isinstance(value, str) or value not in MINI_WINDOW_SIZES or value == self.mini_player_style:
            return False
        try:
            self._store.setValue(MINI_PLAYER_STYLE.key, value)
        except (RuntimeError, TypeError, ValueError):
            LOGGER.warning("Could not store floating player style", exc_info=True)
            return False
        return self.flush()

    @property
    def has_window_placement(self) -> bool:
        """Whether a complete, valid full-window placement was persisted."""

        try:
            values = (
                self._stored_int(WINDOW_X.key),
                self._stored_int(WINDOW_Y.key),
                self._stored_int(WINDOW_WIDTH.key),
                self._stored_int(WINDOW_HEIGHT.key),
            )
            return (
                all(value is not None for value in values)
                and values[2] >= MIN_WINDOW_WIDTH
                and values[3] >= MIN_WINDOW_HEIGHT
            )
        except (AttributeError, RuntimeError):
            LOGGER.warning("Could not inspect persisted window placement", exc_info=True)
            return False

    @property
    def has_mini_window_placement(self) -> bool:
        """Whether a distinct Floating Player rectangle has been persisted."""

        try:
            values = (
                self._stored_int(MINI_PLAYER_X.key),
                self._stored_int(MINI_PLAYER_Y.key),
                self._stored_int(MINI_PLAYER_WIDTH.key),
                self._stored_int(MINI_PLAYER_HEIGHT.key),
            )
            return (
                all(value is not None for value in values)
                and values[2] >= MINI_WINDOW_WIDTH
                and values[3] >= MINI_WINDOW_HEIGHT
            )
        except (AttributeError, RuntimeError):
            LOGGER.warning("Could not inspect persisted Floating Player placement", exc_info=True)
            return False

    @property
    def mini_window_x(self) -> int:
        return self._read_int(MINI_PLAYER_X.key, int(MINI_PLAYER_X.default))

    @property
    def mini_window_y(self) -> int:
        return self._read_int(MINI_PLAYER_Y.key, int(MINI_PLAYER_Y.default))

    @property
    def mini_window_width(self) -> int:
        return max(
            MINI_WINDOW_WIDTH,
            self._read_int(MINI_PLAYER_WIDTH.key, int(MINI_PLAYER_WIDTH.default)),
        )

    @property
    def mini_window_height(self) -> int:
        return max(
            MINI_WINDOW_HEIGHT,
            self._read_int(MINI_PLAYER_HEIGHT.key, int(MINI_PLAYER_HEIGHT.default)),
        )

    @property
    def volume(self) -> float:
        value = self._read_float(VOLUME.key, float(VOLUME.default))
        if not math.isfinite(value):
            LOGGER.warning("Invalid persisted volume; using default")
            return float(VOLUME.default)
        if not 0.0 <= value <= 1.0:
            LOGGER.warning("Out-of-range persisted volume; clamping to contract range")
        return max(0.0, min(1.0, value))

    @property
    def last_nonzero_volume(self) -> float:
        value = self._read_float(LAST_NONZERO_VOLUME.key, float(LAST_NONZERO_VOLUME.default))
        return max(0.001, min(1.0, value)) if math.isfinite(value) else float(LAST_NONZERO_VOLUME.default)

    @last_nonzero_volume.setter
    def last_nonzero_volume(self, value: float) -> None:
        numeric_value = float(value)
        if not math.isfinite(numeric_value) or numeric_value <= 0:
            raise SettingsError("Last non-zero volume must be positive and finite")
        self._store.setValue(LAST_NONZERO_VOLUME.key, min(1.0, numeric_value))

    @property
    def output_device_id(self) -> str:
        return self._read_str(OUTPUT_DEVICE_ID.key, "").strip()

    @property
    def close_behavior(self) -> CloseBehavior:
        raw_value = self._read_str(
            CLOSE_BEHAVIOR.key, CloseBehavior.EXIT_APPLICATION.value
        ).strip().lower()
        if raw_value == "minimize":
            # FrameworkTransition01 persisted the old window-minimize policy.
            # Its closest product meaning is now the explicit system-tray
            # policy, so normalize the schema once without losing the choice.
            try:
                self._store.setValue(
                    CLOSE_BEHAVIOR.key, CloseBehavior.CLOSE_TO_TRAY.value
                )
                self._sync()
            except (RuntimeError, TypeError, ValueError, SettingsError):
                LOGGER.warning(
                    "Could not persist legacy close-behavior migration",
                    exc_info=True,
                )
            return CloseBehavior.CLOSE_TO_TRAY
        return self._read_enum(
            CLOSE_BEHAVIOR.key,
            CloseBehavior,
            CloseBehavior.EXIT_APPLICATION,
        )

    @close_behavior.setter
    def close_behavior(self, value: CloseBehavior | str) -> None:
        self._write_enum(CLOSE_BEHAVIOR.key, value, CloseBehavior)

    @property
    def interface_appearance(self) -> str:
        # IDs are case-sensitive. Reading a newer ID must not rewrite it.
        default = str(INTERFACE_APPEARANCE.default)
        # Preserve the library preview choice until the first explicit global change.
        legacy = self._read_str(LEGACY_LIBRARY_APPEARANCE_KEY, default)
        value = self._read_str(INTERFACE_APPEARANCE.key, legacy)
        # Missing choices use the default. An unrecognized saved ID keeps the safe classic fallback.
        return value if value in INTERFACE_APPEARANCES else "classic"

    def save_interface_appearance(self, value: str) -> bool:
        if not isinstance(value, str) or value not in INTERFACE_APPEARANCES or value == self.interface_appearance:
            return False
        try:
            self._store.setValue(INTERFACE_APPEARANCE.key, value)
        except (RuntimeError, TypeError, ValueError):
            LOGGER.warning("Could not store interface appearance", exc_info=True)
            return False
        return self.flush()

    @property
    def bar_tint(self) -> str:
        default = str(BAR_TINT.default)
        value = self._read_str(BAR_TINT.key, default)
        return value if value in BAR_TINTS else default

    def save_bar_tint(self, value: str) -> bool:
        if not isinstance(value, str) or value not in BAR_TINTS or value == self.bar_tint:
            return False
        try:
            self._store.setValue(BAR_TINT.key, value)
        except (RuntimeError, TypeError, ValueError):
            LOGGER.warning("Could not store glass bar tint", exc_info=True)
            return False
        return self.flush()

    @staticmethod
    def _rgb_color(value: object) -> str | None:
        return value.lower() if isinstance(value, str) and re.fullmatch(r"#[0-9a-fA-F]{6}", value) else None

    @property
    def accent_color(self) -> str:
        default = str(ACCENT_COLOR.default)
        return self._rgb_color(self._read_str(ACCENT_COLOR.key, default)) or default

    def save_accent_color(self, value: str) -> bool:
        color = self._rgb_color(value)
        if color is None or color == self.accent_color:
            return False
        try:
            self._store.setValue(ACCENT_COLOR.key, color)
        except (RuntimeError, TypeError, ValueError):
            LOGGER.warning("Could not store interface accent color", exc_info=True)
            return False
        return self.flush()

    @property
    def playlist_grid(self) -> bool:
        return self._read_bool(PLAYLIST_GRID.key, bool(PLAYLIST_GRID.default))

    @playlist_grid.setter
    def playlist_grid(self, value: bool) -> None:
        self._store.setValue(PLAYLIST_GRID.key, bool(value))

    @property
    def catalog_grids(self) -> dict[str, bool]:
        return {name: self._read_bool(entry.key, bool(entry.default)) for name, entry in CATALOG_GRIDS.items()}

    def save_catalog_grid(self, section: str, value: bool) -> bool:
        entry = CATALOG_GRIDS.get(section)
        if not entry or self.catalog_grids[section] == value:
            return False
        try:
            self._store.setValue(entry.key, bool(value))
        except (RuntimeError, TypeError, ValueError):
            LOGGER.warning("Could not store catalog layout", exc_info=True)
            return False
        return self.flush()

    @property
    def library_sidebar_width(self) -> int:
        value = self._read_int(LIBRARY_SIDEBAR_WIDTH.key, int(LIBRARY_SIDEBAR_WIDTH.default))
        return value if LIBRARY_SIDEBAR_MIN <= value <= LIBRARY_SIDEBAR_LIMIT else 0

    def save_library_sidebar_width(self, value: int) -> bool:
        if type(value) is not int or (value != 0 and not LIBRARY_SIDEBAR_MIN <= value <= LIBRARY_SIDEBAR_LIMIT):
            return False
        if value == self.library_sidebar_width:
            return False
        try:
            self._store.setValue(LIBRARY_SIDEBAR_WIDTH.key, value)
        except (RuntimeError, TypeError, ValueError):
            LOGGER.warning("Could not store library sidebar width", exc_info=True)
            return False
        return self.flush()

    @property
    def playlist_page_size(self) -> int:
        raw = self._store.value(PLAYLIST_PAGE_SIZE.key, PLAYLIST_PAGE_SIZE.default)
        return next((n for n in PLAYLIST_PAGE_SIZES if str(n) == str(raw)), PLAYLIST_PAGE_SIZE.default)

    @playlist_page_size.setter
    def playlist_page_size(self, value: int) -> None:
        if type(value) is not int or value not in PLAYLIST_PAGE_SIZES:
            raise ValueError("Invalid playlist page size")
        self._store.setValue(PLAYLIST_PAGE_SIZE.key, value)

    @property
    def online_analysis(self) -> bool:
        return self._read_bool("playback/onlineAnalysis", True)

    @online_analysis.setter
    def online_analysis(self, value: bool) -> None:
        self._store.setValue("playback/onlineAnalysis", bool(value))

    @property
    def online_quality(self) -> str:
        value = self._store.value("playback/neteaseQuality", "standard")
        return value if value in ("standard", "higher", "exhigh", "lossless") else "standard"

    @online_quality.setter
    def online_quality(self, value: str) -> None:
        if value not in ("standard", "higher", "exhigh", "lossless"):
            raise ValueError("Invalid NetEase quality")
        self._store.setValue("playback/neteaseQuality", value)

    @property
    def double_click_policy(self) -> DoubleClickPolicy:
        return self._read_enum(
            DOUBLE_CLICK_POLICY.key,
            DoubleClickPolicy,
            DoubleClickPolicy.REPLACE_CONTEXT,
        )

    @double_click_policy.setter
    def double_click_policy(self, value: DoubleClickPolicy | str) -> None:
        self._write_enum(DOUBLE_CLICK_POLICY.key, value, DoubleClickPolicy)

    @staticmethod
    def normalize_core_size(value: object) -> int:
        if isinstance(value, bool):
            raise ValueError("Core size must be a percentage")
        number = float(value)
        if not math.isfinite(number):
            raise ValueError("Core size must be finite")
        return max(CORE_SIZE_MIN, min(CORE_SIZE_MAX, round(number)))

    @property
    def core_size(self) -> int:
        try:
            return self.normalize_core_size(self._store.value(CORE_SIZE.key, CORE_SIZE.default))
        except (TypeError, ValueError, OverflowError, RuntimeError):
            return int(CORE_SIZE.default)

    @core_size.setter
    def core_size(self, value: int) -> None:
        self._store.setValue(CORE_SIZE.key, self.normalize_core_size(value))

    @property
    def show_core_artwork(self) -> bool:
        return self._read_bool(
            SHOW_CORE_ARTWORK.key, bool(SHOW_CORE_ARTWORK.default)
        )

    @show_core_artwork.setter
    def show_core_artwork(self, value: bool) -> None:
        try:
            self._store.setValue(SHOW_CORE_ARTWORK.key, bool(value))
        except (RuntimeError, TypeError, ValueError) as error:
            raise SettingsError("Invalid core artwork preference") from error

    @property
    def core_rhythm(self) -> bool:
        return self._read_bool(CORE_RHYTHM.key, bool(CORE_RHYTHM.default))

    def save_core_rhythm(self, enabled: bool) -> bool:
        try:
            self._store.setValue(CORE_RHYTHM.key, bool(enabled))
        except (RuntimeError, TypeError, ValueError):
            LOGGER.warning("Could not store core rhythm preference", exc_info=True)
            return False
        return self.flush()

    @property
    def frequency_ripples(self) -> bool:
        return self._read_bool(FREQUENCY_RIPPLES.key, bool(FREQUENCY_RIPPLES.default))

    def save_frequency_ripples(self, enabled: bool) -> bool:
        try:
            self._store.setValue(FREQUENCY_RIPPLES.key, bool(enabled))
        except (RuntimeError, TypeError, ValueError):
            LOGGER.warning("Could not store frequency ripple preference", exc_info=True)
            return False
        return self.flush()

    @property
    def spectrum_style(self) -> SpectrumStyle:
        return self._read_enum(
            SPECTRUM_STYLE.key,
            SpectrumStyle,
            SpectrumStyle.ORBIT,
            retired=("horizon",),
        )

    @spectrum_style.setter
    def spectrum_style(self, value: SpectrumStyle | str) -> None:
        self._write_enum(SPECTRUM_STYLE.key, value, SpectrumStyle)

    @staticmethod
    def normalize_rave(key: str, raw: object) -> str | int | bool | None:
        if key not in RAVE:
            return None
        if key == "raveScene":
            return raw if isinstance(raw, str) and raw in ("festival", "club") else None
        if key not in RAVE_RANGES:
            return raw if isinstance(raw, bool) else None
        if isinstance(raw, bool):
            return None
        lo, hi = RAVE_RANGES[key]
        try:
            return max(lo, min(hi, round(float(raw))))
        except (ValueError, TypeError, OverflowError):
            return None

    @property
    def rave(self):
        return self._scene_values(RAVE, self.normalize_rave)

    def set_rave(self, key: str, raw: object) -> bool:
        return self._set_scene_value(RAVE, key, self.normalize_rave(key, raw))

    @staticmethod
    def normalize_echo(key: str, raw: object) -> str | int | bool | None:
        if key not in ECHO:
            return None
        if key == "echoStyle":
            return raw if isinstance(raw, str) and raw in ECHO_STYLES else None
        if key not in ECHO_RANGES:
            return raw if isinstance(raw, bool) else None
        if isinstance(raw, bool):
            return None
        lo, hi = ECHO_RANGES[key]
        try:
            return max(lo, min(hi, round(float(raw))))
        except (ValueError, TypeError, OverflowError):
            return None

    @property
    def echo(self):
        return self._scene_values(ECHO, self.normalize_echo)

    def _scene_values(self, entries, normalize):
        values = {}
        for key, entry in entries.items():
            if isinstance(entry.default, bool):
                value = self._read_bool(entry.key, entry.default)
            else:
                value = normalize(key, self._read_str(entry.key, str(entry.default)))
            values[key] = entry.default if value is None else value
        return values

    def set_echo(self, key: str, raw: object) -> bool:
        return self._set_scene_value(ECHO, key, self.normalize_echo(key, raw))

    def _set_scene_value(self, entries, key, value):
        if value is None:
            return False
        try:
            self._store.setValue(entries[key].key, value)
        except (RuntimeError, TypeError, ValueError):
            LOGGER.warning("Could not store scene preference %s", key, exc_info=True)
            return False
        return True

    @staticmethod
    def normalize_filament(key, raw):
        if key not in FILAMENT_SETTINGS or isinstance(raw, bool):
            return None
        if key.endswith("Palette"):
            return raw if raw in ("gold", "mint", "ice", "violet", "rose", "duet",
                                   "artwork", "custom", "random") else None
        if key.endswith(("Primary", "Secondary")):
            return SettingsService._environment_value("primary", raw)
        try:
            lo, hi = (30, 260) if key.endswith("Count") else (0, 100)
            if key == "aetherReturnMs":
                lo, hi = 120, 520
            return max(lo, min(hi, round(float(raw))))
        except (TypeError, ValueError, OverflowError):
            return None

    def _filament_values(self, definitions):
        values = {}
        for key, entry in definitions.items():
            value = self.normalize_filament(key, self._store.value(entry.key, entry.default))
            values[key] = entry.default if value is None else value
        return values

    @property
    def nexus(self):
        return self._filament_values(NEXUS)

    @property
    def aether(self):
        values = self._filament_values(AETHER)
        # Preserve an explicit opt-out, never convert a spring amplitude.
        if not self._store.contains(AETHER["aetherScatter"].key):
            old = self._store.value("appearance/aether/response")
            if not isinstance(old, bool) and old in (0, "0"):
                values["aetherScatter"] = 0
        return values

    def set_filament(self, key, raw):
        value = self.normalize_filament(key, raw)
        if value is None or self._store.value(FILAMENT_SETTINGS[key].key) == value:
            return False
        try:
            self._store.setValue(FILAMENT_SETTINGS[key].key, value)
        except (RuntimeError, TypeError, ValueError):
            LOGGER.warning("Could not queue filament preference", exc_info=True)
            return False
        return True

    @property
    def lyric_scale(self) -> int:
        default = int(LYRIC_SCALE.default)
        raw = self._read_str(LYRIC_SCALE.key, str(default))
        return next((scale for scale in LYRIC_SCALE_CHOICES if raw == str(scale)), default)

    def save_lyric_scale(self, value: int) -> bool:
        if type(value) is not int or value not in LYRIC_SCALE_CHOICES or value == self.lyric_scale:
            return False
        try:
            self._store.setValue(LYRIC_SCALE.key, value)
        except (RuntimeError, TypeError, ValueError):
            LOGGER.warning("Could not store lyric scale", exc_info=True)
            return False
        return self.flush()

    @property
    def lyric_return_seconds(self) -> int:
        default = int(LYRIC_RETURN_SECONDS.default)
        raw = self._read_str(LYRIC_RETURN_SECONDS.key, str(default))
        return next((delay for delay in LYRIC_RETURN_CHOICES if raw == str(delay)), default)

    def save_lyric_return_seconds(self, value: int) -> bool:
        if type(value) is not int or value not in LYRIC_RETURN_CHOICES or value == self.lyric_return_seconds:
            return False
        try:
            self._store.setValue(LYRIC_RETURN_SECONDS.key, value)
        except (RuntimeError, TypeError, ValueError):
            LOGGER.warning("Could not store lyric return delay", exc_info=True)
            return False
        return self.flush()

    @staticmethod
    def _environment_value(key: str, raw: object) -> str | int | None:
        if key in ("primary", "secondary"):
            return SettingsService._rgb_color(raw)
        if key in ENVIRONMENT_CHOICES:
            return raw if isinstance(raw, str) and raw in ENVIRONMENT_CHOICES[key] else None
        if key not in ENVIRONMENT or isinstance(raw, bool):
            return None
        try:
            value = float(raw)
        except (TypeError, ValueError, OverflowError):
            return None
        if not math.isfinite(value):
            return None
        if key == "hold":
            return max(30, min(60, round(value)))
        return max(0, min(100, round(value)))

    @staticmethod
    def _profile_key(key: str, kind: str) -> str:
        if key in ENVIRONMENT_PROFILE_KEYS:
            return f"environment/profiles/{kind}/{key}"
        return ENVIRONMENT[key].key

    @staticmethod
    def environment_defaults(kind: str) -> dict[str, str | int]:
        defaults = {key: ENVIRONMENT[key].default for key in ENVIRONMENT_PROFILE_KEYS}
        defaults.update(ENVIRONMENT_PROFILE_DEFAULTS.get(kind, {}))
        return defaults

    @property
    def environment(self) -> dict[str, str | int]:
        return self.environment_for_kind()

    def environment_for_kind(self, kind: str | None = None) -> dict[str, str | int]:
        """Read a profile without changing the user's selected global scene."""
        result = {}
        for key, entry in ENVIRONMENT.items():
            if key == "kind" and kind in ENVIRONMENT_CHOICES["kind"]:
                result[key] = kind
                continue
            selected = result.get("kind", "static")
            path = self._profile_key(key, selected)
            profile = ENVIRONMENT_PROFILE_DEFAULTS.get(selected, {})
            default = profile.get(key, entry.default)
            # Preserve legacy seeds, including geometry. Starfield had no prior motion controls.
            inherit = path != entry.key and not (selected == "starfield" and key in profile)
            fallback = self._store.value(entry.key, default) if inherit else default
            value = self._environment_value(key, self._store.value(path, fallback))
            result[key] = default if value is None else value
        return result

    def set_environment(self, key: str, raw: object) -> bool:
        value = self._environment_value(key, raw)
        if value is None or value == self.environment[key]:
            return False
        try:
            self._store.setValue(self._profile_key(key, self.environment["kind"]), value)
        except (RuntimeError, TypeError, ValueError):
            LOGGER.warning("Could not queue environment preference", exc_info=True)
            return False
        return True

    @property
    def material(self) -> Material:
        return self._read_enum(MATERIAL.key, Material, Material(MATERIAL.default))

    @material.setter
    def material(self, value: Material | str) -> None:
        self._write_enum(MATERIAL.key, value, Material)

    @property
    def visual_preset(self) -> VisualPreset:
        preset = self._read_enum(VISUAL_PRESET.key, VisualPreset, VisualPreset(VISUAL_PRESET.default),
                                 retired=("classic", "horizon"))
        if preset == VisualPreset.OSU and self._read_str(VISUAL_PRESET.key, "").strip().lower() == "resonance":
            try:
                self._write_enum(VISUAL_PRESET.key, preset, VisualPreset)
            except SettingsError:
                LOGGER.warning("Could not persist legacy visual preset migration")
        return preset

    @visual_preset.setter
    def visual_preset(self, value: VisualPreset | str) -> None:
        self._write_enum(VISUAL_PRESET.key, value, VisualPreset)

    @output_device_id.setter
    def output_device_id(self, value: str) -> None:
        try:
            self._store.setValue(OUTPUT_DEVICE_ID.key, str(value).strip())
        except (RuntimeError, TypeError, ValueError) as error:
            raise SettingsError("Persistent output device could not be queued") from error

    @volume.setter
    def volume(self, value: float) -> None:
        try:
            numeric_value = float(value)
        except (TypeError, ValueError) as error:
            raise SettingsError("Volume must be a finite number") from error
        if not math.isfinite(numeric_value):
            raise SettingsError("Volume must be a finite number")
        normalized = max(0.0, min(1.0, numeric_value))
        try:
            self._store.setValue(VOLUME.key, normalized)
        except (RuntimeError, TypeError, ValueError) as error:
            raise SettingsError("Persistent volume could not be queued") from error

    @property
    def shortcut_bindings(self) -> dict:
        return self._shortcut_data(SHORTCUT_BINDINGS.key)

    @property
    def global_shortcuts(self) -> dict:
        return self._shortcut_data(GLOBAL_SHORTCUTS.key)

    def _shortcut_data(self, key: str) -> dict:
        raw = self._read_str(key, "{}")
        try:
            bindings = json.loads(raw) if len(raw) < 8192 else {}
        except (ValueError, RecursionError):
            return {}
        return bindings if isinstance(bindings, dict) else {}

    def save_shortcut_bindings(self, changes: dict[str, str]) -> bool:
        return self._save_keys(SHORTCUT_BINDINGS.key, changes)

    def save_global_shortcuts(self, enabled: bool, changes: dict[str, str]) -> bool:
        return self._save_keys(GLOBAL_SHORTCUTS.key, {"enabled": enabled, "bindings": changes})

    def _save_keys(self, key: str, changes: dict) -> bool:
        previous = self._read_str(key, "{}")
        try:
            self._store.setValue(key, json.dumps(changes, sort_keys=True))
            if self.flush():
                return True
            self._store.setValue(key, previous)
        except (RuntimeError, TypeError, ValueError):
            LOGGER.warning("Could not store keyboard shortcuts", exc_info=True)
        return False

    def flush(self) -> bool:
        """Persist pending low-frequency settings without affecting playback runtime."""

        try:
            self._sync()
        except SettingsError:
            LOGGER.warning("Could not persist settings; runtime state remains active")
            return False
        return True

    def save_window_size(self, width: int, height: int) -> bool:
        try:
            self._store.setValue(WINDOW_WIDTH.key, max(MIN_WINDOW_WIDTH, int(width)))
            self._store.setValue(WINDOW_HEIGHT.key, max(MIN_WINDOW_HEIGHT, int(height)))
        except (RuntimeError, TypeError, ValueError):
            LOGGER.warning("Could not queue window size persistence", exc_info=True)
            return False
        return self.flush()

    def save_window_state(
        self,
        *,
        x: int,
        y: int,
        width: int,
        height: int,
        screen_name: str,
        maximized: bool,
        mini_player: bool,
        mini_x: int | None = None,
        mini_y: int | None = None,
        mini_width: int | None = None,
        mini_height: int | None = None,
    ) -> bool:
        """Persist a restorable normal-window placement and presentation flags."""

        try:
            self._store.setValue(WINDOW_X.key, int(x))
            self._store.setValue(WINDOW_Y.key, int(y))
            self._store.setValue(WINDOW_WIDTH.key, max(MIN_WINDOW_WIDTH, int(width)))
            self._store.setValue(WINDOW_HEIGHT.key, max(MIN_WINDOW_HEIGHT, int(height)))
            self._store.setValue(WINDOW_SCREEN.key, str(screen_name))
            self._store.setValue(WINDOW_MAXIMIZED.key, bool(maximized))
            self._store.setValue(MINI_PLAYER.key, bool(mini_player))
            if None not in {mini_x, mini_y, mini_width, mini_height}:
                self._store.setValue(MINI_PLAYER_X.key, int(mini_x))
                self._store.setValue(MINI_PLAYER_Y.key, int(mini_y))
                self._store.setValue(
                    MINI_PLAYER_WIDTH.key, max(MINI_WINDOW_WIDTH, int(mini_width))
                )
                self._store.setValue(
                    MINI_PLAYER_HEIGHT.key,
                    max(MINI_WINDOW_HEIGHT, int(mini_height)),
                )
        except (RuntimeError, TypeError, ValueError):
            LOGGER.warning("Could not queue window state persistence", exc_info=True)
            return False
        return self.flush()

    def save_mini_player(self, enabled: bool) -> bool:
        try:
            self._store.setValue(MINI_PLAYER.key, bool(enabled))
        except (RuntimeError, TypeError, ValueError):
            LOGGER.warning("Could not queue mini-player persistence", exc_info=True)
            return False
        return True

    def _sync(self) -> None:
        try:
            self._store.sync()
            status = self._store.status()
        except RuntimeError as error:
            raise SettingsError("Persistent settings could not be written") from error
        if status != QSettings.Status.NoError:
            raise SettingsError("Persistent settings could not be written")

    def _read_int(self, key: str, default: int) -> int:
        try:
            return int(self._store.value(key, default))
        except (TypeError, ValueError, RuntimeError):
            LOGGER.warning("Invalid persisted setting %s; using default", key)
            return default

    def _read_float(self, key: str, default: float) -> float:
        try:
            return float(self._store.value(key, default))
        except (TypeError, ValueError, RuntimeError):
            LOGGER.warning("Invalid persisted setting %s; using default", key)
            return default

    def _read_str(self, key: str, default: str) -> str:
        try:
            value = self._store.value(key, default)
            return value if isinstance(value, str) else str(value)
        except RuntimeError:
            LOGGER.warning("Invalid persisted setting %s; using default", key)
            return default

    def _read_bool(self, key: str, default: bool) -> bool:
        try:
            value = self._store.value(key, default)
        except RuntimeError:
            LOGGER.warning("Invalid persisted setting %s; using default", key)
            return default
        if isinstance(value, bool):
            return value
        if isinstance(value, int):
            return bool(value)
        if isinstance(value, str):
            normalized = value.strip().casefold()
            if normalized in {"1", "true", "yes", "on"}:
                return True
            if normalized in {"0", "false", "no", "off"}:
                return False
        LOGGER.warning("Invalid persisted setting %s; using default", key)
        return default

    def _stored_int(self, key: str) -> int | None:
        """Read only an explicitly persisted integer without applying defaults."""

        try:
            if not self._store.contains(key):
                return None
            return int(self._store.value(key))
        except (AttributeError, TypeError, ValueError, RuntimeError):
            return None

    def _read_enum(self, key: str, enum_type: type, default: object, *, retired=()):
        raw_value = self._read_str(key, str(getattr(default, "value", default))).strip().lower()
        if raw_value in retired:
            return default
        try:
            return enum_type(raw_value)
        except (TypeError, ValueError):
            LOGGER.warning("Invalid persisted setting %s; using default", key)
            return default

    def _write_enum(self, key: str, value: object, enum_type: type) -> None:
        try:
            normalized = value if isinstance(value, enum_type) else enum_type(str(value))
            self._store.setValue(key, normalized.value)
        except (RuntimeError, TypeError, ValueError) as error:
            raise SettingsError(f"Invalid value for setting {key}") from error
