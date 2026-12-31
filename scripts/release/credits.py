"""Read and validate the license snapshots for this build."""
from hashlib import sha256
from .selection import ROOT

NOTICES = {
    "Qt-attributions.txt": "5390a6c73823ed0cf9e9fdb76b628bd24b561b9fd7257a83c9e10a186c999237",
    "Chromium-PDF-attributions.txt": "a362e0ba4fd2b01bf55f0e564712580d4798580478ad7a4d4edddc599ecfa41e",
    "MPL-2.0.txt": "fab3dd6bdab226f1c08630b1dd917e11fcb4ec5e1e020e2c16f83a0a13863e85",
    "Qt-source-index.txt": "e1dfa7b3c45c34750a57f338567c23f425227bd840cc62bb1a91685b0d312d02",
}


def notice(name):
    content = {"GPL-2.0-only.txt": "121", "GPL-3.0-only.txt": "122",
               "LGPL-2.1-only.txt": "123", "LGPL-3.0-only.txt": "124",
               "Qt-attributions.txt": "126", "MPL-2.0.txt": "125",
               "Chromium-PDF-attributions.txt": "119", "Qt-source-index.txt": "127"}
    return ROOT / "LICENSES" / (content[name] + ".txt")


def notices():
    for name, digest in NOTICES.items():
        path = notice(name)
        if sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError(f"Recheck notice: {name}")
        yield name, path, digest


def codec_notices(app):
    """Query only binaries already verified against the runtime lock."""
    import ctypes
    import os
    import subprocess

    parts = ["Qt Multimedia 6.12.1 / FFmpeg 9.0.2"]
    qt = (app / "player/packages/PySide6").resolve(strict=True)
    with os.add_dll_directory(str(qt)):
        for module in ("avcodec-63", "avformat-63", "avutil-61", "swresample-7", "swscale-10"):
            dll = ctypes.CDLL(str(qt / (module + ".dll")))
            parts.append(module)
            for suffix in ("license", "configuration"):
                query = getattr(dll, module.split("-")[0] + "_" + suffix)
                query.restype = ctypes.c_char_p
                parts.append(query().decode("utf8"))
            if "LGPL version 2.1" not in parts[-2] or "--enable-shared" not in parts[-1]:
                raise ValueError("Reassess Qt codec licensing")
    for name in ("ffmpeg.exe", "ffprobe.exe"):
        for flag in ("-version", "-L", "-buildconf"):
            raw = subprocess.check_output([app / "media" / name, "-hide_banner", flag], timeout=20,
                                          stderr=subprocess.STDOUT, creationflags=subprocess.CREATE_NO_WINDOW)
            text = raw.decode("utf8").replace("\r", "").strip()
            if flag == "-version" and not all(x in text for x in (
                    "8.1.1-full_build", "--enable-static", "--enable-gpl", "--enable-version3")):
                raise ValueError("Reassess CLI codec licensing")
            parts.extend(("\n" + name + " " + flag, text))
    return ("\n".join(parts) + "\n").encode()
