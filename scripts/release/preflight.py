"""External smoke driver run by the embedded interpreters, never a shipped module."""
import os
from pathlib import Path
import sys

root = Path(sys.argv[1]).resolve()
if not (sys.flags.isolated and sys.flags.no_site and sys.dont_write_bytecode and
        all(Path(p).resolve().is_relative_to(root) for p in sys.path)):
    raise RuntimeError("Uncontrolled Python environment")
if sys.argv[2] == "engine":
    import torch
    import torchaudio
    from beat_this.inference import Audio2Beats
    from madmom.features.downbeats import DBNDownBeatTrackingProcessor

    print("Runtime ready", torch.__version__, torchaudio.__version__)
else:
    from qonic_player.runtime import layout

    layout.configure()
    os.environ.update(QT_QPA_PLATFORM="offscreen", QT_QUICK_BACKEND="software")
    from PySide6.QtCore import qVersion
    from qonic_player.bootstrap.application import run_application
    from qonic_player.extension_host.music import runtime_available
    from qonic_player.bootstrap.visual_shader_assets import ALL_SHADERS, shader_assets_ready

    if (not layout.packaged or layout.home != root or qVersion() != "6.12.1"
            or layout.video_problem() or layout.rhythm_problem() or not runtime_available("qt.webengine")
            or not shader_assets_ready(layout.qml / "shaders", ALL_SHADERS)):
        raise RuntimeError("Missing desktop runtime or resource")
    if run_application(["QonicPlayer", "--bootstrap-check"]):
        raise RuntimeError("Application failed")
    if any("WebEngine" in name for name in sys.modules):
        raise RuntimeError("Unexpected eager WebEngine initialization")
    print("Runtime ready", qVersion())
