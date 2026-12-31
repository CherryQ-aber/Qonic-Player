"""New profile, no development search paths. Only for build verification."""
import os
from pathlib import Path
import subprocess


def environment(folder):
    folder.mkdir(parents=True)
    windows = Path(os.environ["SystemRoot"])
    env = {k: v for k, v in os.environ.items() if k.upper() in {
        "SYSTEMROOT", "WINDIR", "PROGRAMDATA", "PROGRAMFILES", "PROGRAMFILES(X86)",
        "PROCESSOR_ARCHITECTURE", "NUMBER_OF_PROCESSORS", "COMSPEC", "SYSTEMDRIVE",
        "OS", "PATHEXT", "ALLUSERSPROFILE", "COMMONPROGRAMFILES", "PROGRAMW6432",
    }}
    env["PATH"] = os.pathsep.join(map(str, (windows / "System32", windows)))
    for key in ("LOCALAPPDATA", "APPDATA", "TEMP", "USERPROFILE", "HOME"):
        path = folder / key
        path.mkdir()
        env[key] = str(path)
    env["TMP"] = env["TEMP"]
    return env


def preflight(app, folder):
    env = environment(folder)
    check = Path(__file__).with_name("preflight.py")
    for runtime in ("engine", "player"):
        cmd = [app / runtime / "python.exe", "-I", "-B", "-X", "utf8", check, app, runtime]
        result = subprocess.run(cmd, cwd=folder, env=env, capture_output=True, timeout=150,
                                creationflags=subprocess.CREATE_NO_WINDOW)
        log = result.stdout + result.stderr
        (folder / f"{runtime}.log").write_bytes(log)
        if result.returncode or b"Runtime ready" not in log or any(
                term in log for term in (b"ReferenceError:", b"TypeError:", b"Binding loop", b"ERROR ")):
            raise RuntimeError(log.decode("utf-8", "replace")[-2500:] or f"{runtime} failed")
