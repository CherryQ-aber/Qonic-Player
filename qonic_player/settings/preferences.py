from enum import Enum


class CloseBehavior(str, Enum):
    EXIT_APPLICATION = "exit_application"
    CLOSE_TO_TRAY = "close_to_tray"


class DoubleClickPolicy(str, Enum):
    REPLACE_CONTEXT = "replace_context"
    ADD_TO_QUEUE_AND_PLAY = "add_to_queue_and_play"


class SpectrumStyle(str, Enum):
    OFF = "off"
    ORBIT = "orbit"


class Material(str, Enum):
    SOLID = "solid"
    CLEAR = "clear"
    FROSTED = "frosted"


class VisualPreset(str, Enum):
    PULSE = "pulse"
    FLOW = "flow"
    OSU = "osu"
    NEXUS = "nexus"
    AETHER = "aether"
    ECHO = "echo"
    RAVE = "rave"

    @classmethod
    def _missing_(cls, value):
        # Accept legacy settings and stale clients, always serialize the new ID.
        if value == "resonance":
            return cls.OSU
        return None
