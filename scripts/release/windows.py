"""Native, windowed launcher and version resources. Uses the local x64 MSVC toolchain."""
import os
from pathlib import Path
import shutil
import subprocess

HERE = Path(__file__).resolve().parent


def msvc():
    tools = Path(os.environ["ProgramFiles"]) / "Microsoft Visual Studio"
    default = next(tools.glob("*/Community/VC/Auxiliary/Build/vcvars64.bat"), None)
    path = Path(os.environ.get("QONIC_VCVARS", default or "")).resolve()
    if not path.is_file() or path.name.lower() != "vcvars64.bat":
        raise FileNotFoundError("Set QONIC_VCVARS to vcvars64.bat")
    result = subprocess.check_output(
        [os.environ["COMSPEC"], "/d", "/u", "/c", "call vcvars64.bat >nul && set"], cwd=path.parent,
        encoding="utf-16le", creationflags=subprocess.CREATE_NO_WINDOW)
    return {k.upper(): v for line in result.splitlines() if not line.startswith("=")
            for k, sep, v in [line.partition("=")] if k and sep}


def launcher(app, info, *, source=HERE / "launcher.c"):
    work = app.parent
    env = msvc()
    version = info["internal_version"]
    header = "#define WINDOWS_VERSION " + version.replace(".", ",") + "\n"
    for key, value in (("APP_TITLE", info["title"]), ("FILE_REVISION", version),
                       ("DISPLAY_VERSION", info["display_version"]), ("BUILD_ID", info["build_id"])):
        header += f'#define {key} "{value}\\0"\n'
    if "product" in info:
        header += f'#define QONIC_PRODUCT "{info["product"]}\\0"\n'
        if "developer" in info:
            header += f'#define QONIC_COMPANY "{info["developer"]}\\0"\n'
        if info.get("channel") == "stable" and not info.get("candidate"):
            header += "#define STABLE_BUILD 1\n"
    (work / "version.h").write_text(header, encoding="ascii")

    def run(tool, *args):
        exe = shutil.which(tool + ".exe", path=env["PATH"])
        if not exe:
            raise FileNotFoundError(tool)
        subprocess.run([exe, *args], env=env, cwd=work, check=True,
                       creationflags=subprocess.CREATE_NO_WINDOW)

    run("rc", "/nologo", "/i", str(work), "/i", str(app), "/fo", "launcher.res", HERE / "launcher.rc")
    run("cl", "/nologo", "/utf-8", "/O2", "/MT", "/W3", "/WX", "/guard:cf", source,
        "/link", "/SUBSYSTEM:WINDOWS", "/MACHINE:X64", "/DYNAMICBASE", "/NXCOMPAT", "/GUARD:CF",
        "/OUT:" + str(app / "QonicPlayer.exe"), "launcher.res", "shell32.lib", "user32.lib")
    return env["VCTOOLSVERSION"].rstrip("\\")
