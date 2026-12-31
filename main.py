from qonic_player.runtime import layout


def main(argv=None):
    if not layout.packaged:
        from qonic_player.bootstrap.application import main as start
        return start(argv)

    import os
    import sys
    from ctypes import windll
    from qonic_player.updates import UpdateError
    from qonic_player.updates.storage import Locations
    trial = os.environ.pop("QONIC_UPDATE_TRIAL", "")
    try:
        paths = Locations(layout.home, layout.profile)
        tx = {}
        if trial or paths.journal.exists() or (paths.profile / "updates/install.lock").exists():
            from qonic_player.updates.transaction import before_start
            tx = before_start(paths, trial)
        layout.configure()
        from qonic_player.integration.desktop import intent
        arguments = list(sys.argv if argv is None else argv)
        request = intent(arguments[1:], layout.home)
        if arguments[1:] == ["--recovery"]:
            os.environ["QONIC_SKIP_THIRD_PARTY"] = "1"
        # Never forward arbitrary Qt switches, preview flags or development sources.
        from qonic_player.bootstrap.application import run_application
        code = run_application([sys.argv[0]], update_start=(paths, tx, trial), desktop_request=request)
        if not code:
            return code
        failure = "Startup failed"
    except UpdateError as exc:
        if not trial:
            windll.user32.MessageBoxW(None, str(exc), "Qonic Player", 0x40)
        return 1
    except Exception as exc:
        failure = type(exc).__name__
    try:
        from datetime import datetime
        log = layout.profile / "logs/startup.log"
        log.parent.mkdir(parents=True, exist_ok=True)
        log.write_text(f"{datetime.now().isoformat()} {failure}\n", encoding="utf-8")
    except (KeyError, OSError):
        pass
    if trial:
        return 1
    windll.user32.MessageBoxW(None, "无法启动，请完整解压并检查用户目录权限。"
                             "若上次启用了扩展，请退出后运行 QonicRecovery.exe。",
                             "Qonic Player", 0x10)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
