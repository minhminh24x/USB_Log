"""USB Monitor & Activity Logger v2.0 — CLI & Background Entry Point."""

import argparse
import atexit
import os
import signal
import sys
import webbrowser

# Ensure UTF-8 console output safely on Windows
if sys.platform == "win32":
    try:
        if sys.stdout:
            sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        if sys.stderr:
            sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

from src import __version__
from src.engine import USBMonitorEngine, get_instance_key, resolve_paths, safe_print
from src.storage import format_size
from src import win32_api as w32


def _cmd_status(target: str | None) -> int:
    root_dir, system_dir, drive_letter = resolve_paths(target, app_file=__file__)
    key = get_instance_key(root_dir, drive_letter)
    running = w32.is_instance_running(key)

    engine = USBMonitorEngine(
        target_drive=target,
        enable_mutex=False,
        enable_system_window=False,
        start_session=False,
        app_file=__file__,
    )
    state = engine.state_store.load(default_device_name=engine.volume_info)
    sessions = state.get("sessions", [])
    last = sessions[-1] if sessions else None

    safe_print("=" * 64)
    safe_print(f"USB Monitor v{__version__} — Trang Thai")
    safe_print("=" * 64)
    safe_print(f"Thu muc giam sat : {root_dir}")
    safe_print(f"Nhan o dia       : {engine.volume_info}")
    safe_print(f"Tien trinh ngam  : {'DANG CHAY (ACTIVE)' if running else 'DA DUNG (STOPPED)'}")
    safe_print(f"Tong so lan cam  : {state.get('total_plug_count', 0)}")
    if last:
        safe_print(f"Phien gan nhat   : #{last.get('session_id')} ({last.get('status')})")
        safe_print(f"  Plug-in        : {last.get('plug_in')}")
        safe_print(f"  Plug-out       : {last.get('plug_out')}")
        safe_print(f"  Thoi luong     : {last.get('duration_formatted', '00:00:00')}")
        safe_print(
            f"  Thao tac       : In={last.get('files_in', 0)} ({format_size(last.get('bytes_in', 0))}), "
            f"Out={last.get('files_out', 0)} ({format_size(last.get('bytes_out', 0))}), "
            f"Del={last.get('files_deleted', 0)}, Move={last.get('files_moved', 0)}"
        )
    safe_print(f"Dashboard HTML   : {engine.dashboard_file}")
    safe_print("=" * 64)
    return 0


def _cmd_stop(target: str | None) -> int:
    root_dir, _, drive_letter = resolve_paths(target, app_file=__file__)
    key = get_instance_key(root_dir, drive_letter)
    if w32.signal_stop_event(key):
        safe_print(f"[+] Da gui tin hieu dung an toan toi USB_Monitor cho [{root_dir}].")
        return 0
    safe_print(f"[-] Khong tim thay tien trinh USB_Monitor nao dang chay cho [{root_dir}].")
    return 1


def _cmd_report(target: str | None, open_browser: bool = False) -> int:
    engine = USBMonitorEngine(
        target_drive=target,
        enable_mutex=False,
        enable_system_window=False,
        start_session=False,
        app_file=__file__,
    )
    engine.generate_folder_tree()
    ok = engine.regenerate_dashboard(force=True)
    if ok:
        safe_print(f"[+] Da tao bao cao Dashboard tai: {engine.dashboard_file}")
        if open_browser and os.path.exists(engine.dashboard_file):
            webbrowser.open(f"file:///{engine.dashboard_file.replace(os.sep, '/')}")
        return 0
    safe_print("[!] Khong the tao bao cao Dashboard.")
    return 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="USB_Monitor",
        description="Universal Portable USB Activity Monitor & Audit Logger v" + __version__,
    )
    parser.add_argument("--target", help="Monitor a specific drive or folder path instead of auto-detecting")
    parser.add_argument("--status", action="store_true", help="Print current USB monitoring status and statistics")
    parser.add_argument("--stop", action="store_true", help="Gracefully stop a running monitor instance for this drive")
    parser.add_argument("--report", action="store_true", help="Regenerate folder tree and offline HTML dashboard")
    parser.add_argument("--open-dashboard", action="store_true", help="Regenerate and open offline HTML dashboard in browser")
    parser.add_argument("--version", action="version", version=f"USB Monitor {__version__}")

    args = parser.parse_args(argv)

    if args.status:
        return _cmd_status(args.target)
    if args.stop:
        return _cmd_stop(args.target)
    if args.report or args.open_dashboard:
        return _cmd_report(args.target, open_browser=args.open_dashboard)

    monitor = USBMonitorEngine(target_drive=args.target, app_file=__file__)

    def signal_handler(sig, frame):
        safe_print("\n[*] Nhan tin hieu dung, dang luu phien lam viec an toan...")
        monitor.close_session(reason="SIGNAL")
        sys.exit(0)

    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    atexit.register(monitor.close_session)

    try:
        monitor.run()
    except KeyboardInterrupt:
        monitor.close_session(reason="KEYBOARD_INTERRUPT")
    return 0


if __name__ == "__main__":
    sys.exit(main())
