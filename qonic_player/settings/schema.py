from dataclasses import dataclass


@dataclass(frozen=True)
class SettingDefinition:
    key: str
    default: int | float | str | bool


WINDOW_WIDTH = SettingDefinition("ui/window_width", 1360)
WINDOW_HEIGHT = SettingDefinition("ui/window_height", 860)
WINDOW_X = SettingDefinition("ui/window_x", -1)
WINDOW_Y = SettingDefinition("ui/window_y", -1)
WINDOW_SCREEN = SettingDefinition("ui/window_screen", "")
WINDOW_MAXIMIZED = SettingDefinition("ui/window_maximized", False)
MINI_PLAYER = SettingDefinition("ui/mini_player", False)
MINI_PLAYER_X = SettingDefinition("ui/mini_player_x", -1)
MINI_PLAYER_Y = SettingDefinition("ui/mini_player_y", -1)
MINI_PLAYER_STYLE = SettingDefinition("ui/mini_player_style", "card")
# The poster height maps to whole physical rows at 125%, 150% and 175%.
MINI_WINDOW_SIZES = {"card": (464, 146), "strip": (464, 92), "cover": (304, 336)}
MINI_WINDOW_RADII = {"card": 19, "strip": 16, "cover": 21}
MINI_PLAYER_WIDTH = SettingDefinition("ui/mini_player_width", MINI_WINDOW_SIZES["card"][0])
MINI_PLAYER_HEIGHT = SettingDefinition("ui/mini_player_height", MINI_WINDOW_SIZES["card"][1])
VOLUME = SettingDefinition("playback/volume", 0.8)
LAST_NONZERO_VOLUME = SettingDefinition("playback/last_nonzero_volume", 0.8)
OUTPUT_DEVICE_ID = SettingDefinition("playback/output_device_id", "")
CLOSE_BEHAVIOR = SettingDefinition("general/close_behavior", "exit_application")
SHORTCUT_BINDINGS = SettingDefinition("general/shortcuts", "{}")
GLOBAL_SHORTCUTS = SettingDefinition("general/global_shortcuts", "{}")
INTERFACE_APPEARANCE = SettingDefinition("appearance/interface", "softGlass")
ACCENT_COLOR = SettingDefinition("appearance/accent_color", "#70e6ca")
BAR_TINT = SettingDefinition("appearance/bar_tint", "auto")
# The two existing explicit selections retain their meanings.
BAR_TINTS = ("auto", "adaptive", "dark")
LEGACY_LIBRARY_APPEARANCE_KEY = "library/appearance"
INTERFACE_APPEARANCES = {"classic": "经典", "softGlass": "柔边玻璃"}
PLAYLIST_GRID = SettingDefinition("library/playlist_grid", False)
PLAYLIST_PAGE_SIZE = SettingDefinition("library/playlist_page_size", 100)
PLAYLIST_PAGE_SIZES = (25, 50, 100, 200, 500)
CATALOG_GRIDS = {
    "recommend": SettingDefinition("library/recommend_grid", True),
    "featured": SettingDefinition("library/featured_grid", True),
}
LIBRARY_SIDEBAR_WIDTH = SettingDefinition("library/sidebar_width", 0)  # 0 follows the window
LIBRARY_SIDEBAR_MIN, LIBRARY_SIDEBAR_LIMIT = 168, 360
DOUBLE_CLICK_POLICY = SettingDefinition("playback/double_click_policy", "replace_context")
CORE_SIZE = SettingDefinition("appearance/core_size_percent", 100)
CORE_SIZE_MIN, CORE_SIZE_MAX = 70, 150
CORE_RHYTHM = SettingDefinition("appearance/core_rhythm", True)
SHOW_CORE_ARTWORK = SettingDefinition("appearance/show_core_artwork", True)
FREQUENCY_RIPPLES = SettingDefinition("appearance/frequency_ripples", False)
LYRIC_RETURN_SECONDS = SettingDefinition("lyrics/return_seconds", 5)
LYRIC_RETURN_CHOICES = (3, 5, 8, 10, 0)  # Zero keeps manual browsing until explicitly resumed.
LYRIC_SCALE = SettingDefinition("lyrics/scale_percent", 75)
LYRIC_SCALE_CHOICES = (75, 100, 120)
SPECTRUM_STYLE = SettingDefinition("appearance/spectrum_style", "orbit")
ENVIRONMENT = {
    "kind": SettingDefinition("environment/kind", "static"),
    "composition": SettingDefinition("environment/composition", "center"),
    "palette": SettingDefinition("environment/palette", "studio"),
    "brightness": SettingDefinition("environment/brightness", 70),
    "speed": SettingDefinition("environment/speed", 50),
    "primary": SettingDefinition("environment/primary", "#52bde6"),
    "secondary": SettingDefinition("environment/secondary", "#a379ea"),
    "awakening": SettingDefinition("environment/awakening", "on"),
    "awakeningStyle": SettingDefinition("environment/awakeningStyle", "record"),
    "awakeningEntry": SettingDefinition("environment/awakeningEntry", "auto"),
    "trackStyle": SettingDefinition("environment/trackStyle", "overlay"),
    "hold": SettingDefinition("environment/hold", 45),
    "response": SettingDefinition("environment/response", 75),
}
ENVIRONMENT_PROFILE_KEYS = ("speed", "brightness", "response", "palette", "primary", "secondary")
ENVIRONMENT_PROFILE_DEFAULTS = {
    "geometry": {"speed": 48, "response": 70},
    "starfield": {"speed": 5, "response": 65},
}
ENVIRONMENT_CHOICES = {
    "kind": ("static", "quiet", "field", "aurora", "geometry", "nebula", "artwork", "starfield"),
    "composition": ("center", "environment", "lyrics", "panorama", "minimal", "spectrum"),
    "awakening": ("on", "off"),
    "awakeningStyle": ("record",),
    "awakeningEntry": ("auto", "click"),
    "trackStyle": ("overlay", "stage", "off"),
    "palette": ("studio", "artwork", "theme", "custom"),
}
MATERIAL = SettingDefinition("appearance/material", "clear")
VISUAL_PRESET = SettingDefinition("appearance/visual_preset", "pulse")


def _tension_controls(face: str, *, response: int, propagation: int, local: int):
    return {
        face + key: SettingDefinition(f"appearance/{face}/{key.lower()}", value)
        for key, value in (("Response", response), ("Bass", 50), ("Recovery", 60), ("Propagation", propagation),
                           ("Local", local), ("Detail", 30), ("Stereo", 50))
    }


# Echo owns its stage. Neither the orbit switch nor the general Core size
# is changed by adjusting the record or hiding its lyrics.
ECHO_STYLES = ("walnut", "ink", "neon", "beach", "lotus", "train", "nap", "snow", "deep", "study")
ECHO = {
    "echoCoreRhythm": SettingDefinition("appearance/echo/coreRhythm", False),
    "echoStyle": SettingDefinition("appearance/echo/style", "ink"),
    "echoSize": SettingDefinition("appearance/echo/size", 100),
    "echoRotation": SettingDefinition("appearance/echo/rotation", 100),
    "echoImpactEnabled": SettingDefinition("appearance/echo/impactEnabled", False),
    "echoHalfSpeed": SettingDefinition("appearance/echo/halfSpeed", False),
    "echoImpact": SettingDefinition("appearance/echo/impact", 100),
    "echoIntensity": SettingDefinition("appearance/echo/intensity", 100),
    "echoSpeed": SettingDefinition("appearance/echo/speed", 100),
    "echoSoftness": SettingDefinition("appearance/echo/softness", 50),
    "echoHeight": SettingDefinition("appearance/echo/height", 110),
    "echoSpectrum": SettingDefinition("appearance/echo/spectrum", True),
    "echoRipples": SettingDefinition("appearance/echo/ripples", False),
    "echoLyrics": SettingDefinition("appearance/echo/lyrics", True),
    "echoAmbient": SettingDefinition("appearance/echo/ambient", True),
}
ECHO_RANGES = {
    "echoSize": (70, 110), "echoRotation": (0, 200), "echoImpact": (0, 150),
    "echoIntensity": (0, 150), "echoSpeed": (60, 160), "echoSoftness": (0, 100),
    "echoHeight": (20, 160),
}

# Rave has its own framing and light rig, independent of the generic stage.
RAVE = {
    "raveScene": SettingDefinition("appearance/rave/scene", "festival"),
    "raveSize": SettingDefinition("appearance/rave/size", 100),
    "raveRotation": SettingDefinition("appearance/rave/rotation", 100),
    "raveImpact": SettingDefinition("appearance/rave/impact", 100),
    "raveLights": SettingDefinition("appearance/rave/lights", 100),
    "raveLyrics": SettingDefinition("appearance/rave/lyrics", True),
    "raveAmbient": SettingDefinition("appearance/rave/ambient", True),
}
RAVE_RANGES = {
    "raveSize": (70, 120), "raveRotation": (0, 180),
    "raveImpact": (0, 130), "raveLights": (0, 130),
}

# Each Core owns its controls. Keep theme options separate from the backdrop's profile.
NEXUS = {
    "nexusCount": SettingDefinition("appearance/nexus/count", 155),
    "nexusThickness": SettingDefinition("appearance/nexus/thickness", 45),
    "nexusSeparation": SettingDefinition("appearance/nexus/separation", 44),
    "nexusSpeed": SettingDefinition("appearance/nexus/speed", 36),
    "nexusInner": SettingDefinition("appearance/nexus/inner", 25),
    "nexusWave": SettingDefinition("appearance/nexus/wave", 10),
    "nexusParticles": SettingDefinition("appearance/nexus/particles", 75),
    "nexusGlow": SettingDefinition("appearance/nexus/glow", 48),
    **_tension_controls("nexus", response=42, propagation=12, local=15),
    "nexusPulse": SettingDefinition("appearance/nexus/pulse", 30),
    "nexusPalette": SettingDefinition("appearance/nexus/palette", "gold"),
    "nexusPrimary": SettingDefinition("appearance/nexus/primary", "#35dcff"),
    "nexusSecondary": SettingDefinition("appearance/nexus/secondary", "#ed52cf"),
}
AETHER = {
    "aetherCount": SettingDefinition("appearance/aether/count", 155),
    "aetherThickness": SettingDefinition("appearance/aether/thickness", 60),
    "aetherSeparation": SettingDefinition("appearance/aether/depth", 70),
    "aetherSpeed": SettingDefinition("appearance/aether/speed", 32),
    "aetherInner": SettingDefinition("appearance/aether/inner", 58),
    "aetherWave": SettingDefinition("appearance/aether/wave", 65),
    "aetherParticles": SettingDefinition("appearance/aether/particles", 75),
    "aetherGlow": SettingDefinition("appearance/aether/glow", 64),
    # New units and independent keys. Legacy spring gains are not scatter settings.
    "aetherScatter": SettingDefinition("appearance/aether/scatter", 38),
    "aetherDispersion": SettingDefinition("appearance/aether/dispersion", 55),
    "aetherReturnMs": SettingDefinition("appearance/aether/returnMs", 285),
    "aetherPalette": SettingDefinition("appearance/aether/palette", "duet"),
    "aetherPrimary": SettingDefinition("appearance/aether/primary", "#08dafb"),
    "aetherSecondary": SettingDefinition("appearance/aether/secondary", "#fc29ed"),
}
FILAMENT_SETTINGS = {**NEXUS, **AETHER}

# Atomic pair and explicit engine choice in one QSettings value.
RHYTHM_ENGINE_CONFIG = SettingDefinition("analysis/rhythm_engine_config", "")

# The Full application shell remains usable down to 1100 x 700 DIP. New processes target the
# larger schema default above and clamp that target to the primary work area.
MIN_WINDOW_WIDTH = 1100
MIN_WINDOW_HEIGHT = 700
# Lower bounds for persisted mini rectangles, including legacy placements.
MINI_WINDOW_WIDTH = min(size[0] for size in MINI_WINDOW_SIZES.values())
MINI_WINDOW_HEIGHT = min(size[1] for size in MINI_WINDOW_SIZES.values())
