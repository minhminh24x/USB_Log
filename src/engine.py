"""Core USB Monitor Engine v2.0 (Event-Driven, Thread-Safe, Safe-Eject Ready)."""

import ctypes
from ctypes import wintypes
import getpass
import os
import platform
import socket
import sys
import threading
import time
from collections import defaultdict
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

from . import __version__
from .alerts import AlertDispatcher
from .config import load_config
from .dashboard import generate_dashboard
from .storage import (
    AtomicStateStore,
    MultiFormatLogger,
    compute_sha256,
    format_size,
    safe_file_size,
)
from .tree import FolderTreeBuilder
from . import win32_api as w32


def safe_print(msg: str) -> None:
    try:
        print(msg)
    except Exception:
        try:
            print(str(msg).encode("ascii", errors="replace").decode("ascii"))
        except Exception:
            pass


def resolve_paths(target_drive: Optional[str] = None, app_file: Optional[str] = None) -> Tuple[str, str, str]:
    """Resolve `(root_dir, system_dir, drive_letter)` reliably for both script and PyInstaller `.exe`."""
    if target_drive:
        root_dir = os.path.abspath(target_drive)
    else:
        if getattr(sys, "frozen", False):
            app_path = sys.executable
        else:
            app_path = os.path.abspath(app_file or __file__)

        app_dir = os.path.dirname(os.path.abspath(app_path))
        drive_prefix = os.path.splitdrive(app_dir)[0]
        drive_root = (drive_prefix + "\\") if drive_prefix else app_dir
        parent_dir = os.path.abspath(os.path.join(app_dir, ".."))

        if app_dir.lower() == drive_root.lower() or parent_dir.lower() == drive_root.lower():
            root_dir = drive_root
        else:
            root_dir = app_dir

    drive_letter = os.path.splitdrive(root_dir)[0]

    if os.path.exists(os.path.join(root_dir, "USB_Log")):
        system_dir = os.path.join(root_dir, "USB_Log")
    elif os.path.exists(os.path.join(root_dir, ".system")):
        system_dir = os.path.join(root_dir, ".system")
    else:
        system_dir = root_dir

    return root_dir, system_dir, drive_letter


def get_instance_key(root_dir: str, drive_letter: str) -> str:
    """Return a clean unique key for Win32 named mutex / stop event."""
    drive_root = (drive_letter + "\\") if drive_letter else ""
    if drive_letter and os.path.normcase(os.path.normpath(root_dir)) == os.path.normcase(os.path.normpath(drive_root)):
        return drive_letter.replace(":", "").upper()
    # For custom directory monitoring (e.g., dev/test), hash the path so it doesn't collide with whole-drive monitors
    import hashlib
    digest = hashlib.md5(os.path.normcase(os.path.abspath(root_dir)).encode("utf-8")).hexdigest()[:10]
    return f"DIR_{digest}"


class USBMonitorEngine:
    """Universal Portable USB Activity Monitor & Audit Logger Engine (v2.0)."""

    def __init__(
        self,
        target_drive: Optional[str] = None,
        enable_mutex: bool = True,
        enable_system_window: bool = True,
        start_session: bool = True,
        app_file: Optional[str] = None,
        printer: Callable[[str], None] = safe_print,
    ):
        self._print = printer
        self.root_dir, self.system_dir, self.drive_letter = resolve_paths(target_drive, app_file=app_file)
        self.instance_key = get_instance_key(self.root_dir, self.drive_letter)

        self.volume_info, self.filesystem, self.volume_serial = w32.get_volume_info(
            self.drive_letter if self.drive_letter else self.root_dir
        )

        # Single-Instance Named Mutex (with Global -> Local fallback)
        self.instance_mutex: Optional[int] = None
        if enable_mutex:
            h_mutex, already_exists = w32.create_single_instance_mutex(self.instance_key)
            self.instance_mutex = h_mutex
            if already_exists:
                self._print(
                    f"[!] Da co mot tien trinh USB_Monitor dang chay cho [{self.root_dir}]. Thoat de tranh trung lap."
                )
                if self.instance_mutex:
                    w32.kernel32.CloseHandle(self.instance_mutex)
                    self.instance_mutex = None
                sys.exit(0)

        self.stop_event_handle = w32.create_stop_event(self.instance_key) if enable_mutex else None

        # Storage directories & configuration
        self.config_file = os.path.join(self.system_dir, "config.json")
        self.config = load_config(self.config_file, create_if_missing=True)

        self.data_dir = os.path.join(self.system_dir, ".usb_data")
        self.logs_dir = os.path.join(self.system_dir, "USB_Logs")
        os.makedirs(self.data_dir, exist_ok=True)
        os.makedirs(self.logs_dir, exist_ok=True)

        self.state_file = os.path.join(self.data_dir, "state.json")
        self.root_tree_file = os.path.join(self.logs_dir, "root.txt")
        self.dashboard_file = os.path.join(self.logs_dir, "dashboard.html")

        self.state_store = AtomicStateStore(self.state_file)
        self.logger = MultiFormatLogger(
            self.logs_dir,
            max_log_size_mb=int(self.config.get("max_log_size_mb", 10)),
            printer=self._print,
        )
        self.txt_log_file = self.logger.txt_file
        self.md_log_file = self.logger.md_file
        self.jsonl_log_file = self.logger.jsonl_file

        self.ignored_dirs: Set[str] = set(self.config.get("ignored_dirs", []))
        self.ignored_extensions: Set[str] = set(self.config.get("ignored_extensions", []))
        self.tree_builder = FolderTreeBuilder(
            ignored_dirs=self.ignored_dirs,
            max_depth=int(self.config.get("tree_max_depth", 12)),
        )
        self.alerts = AlertDispatcher(self.config.get("alerts", {}))

        # Runtime flags & synchronization primitives
        self._stop_flag = threading.Event()
        self._close_lock = threading.Lock()
        self._closed = False
        self.is_running = True

        self.session_id = 0
        self.plug_count = 0
        self.session_start_time: Optional[datetime] = None
        self.host_name = socket.gethostname()
        try:
            self.user_name = getpass.getuser()
        except Exception:
            self.user_name = os.environ.get("USERNAME", "unknown")
        self.os_version = f"{platform.system()} {platform.release()}"

        # Per-session counters (protected by _stats_lock)
        self._stats_lock = threading.Lock()
        self._session_stats: Dict[str, int] = {
            "files_in": 0,
            "files_out": 0,
            "files_added": 0,
            "files_deleted": 0,
            "files_moved": 0,
            "files_modified": 0,
            "bytes_in": 0,
            "bytes_out": 0,
            "veracrypt_mounts": 0,
        }

        # Directory watcher handles & threads (only owner thread closes handle!)
        self._handles_lock = threading.Lock()
        self.active_handles: Dict[str, int] = {}
        self._watcher_threads: Dict[str, threading.Thread] = {}

        # Folder tree state & known directories (protected by _tree_lock)
        self._tree_lock = threading.Lock()
        self._known_dirs: Set[str] = set()
        self._last_tree_text: str = ""

        # Debounce / Aggregation buffer
        self.event_buffer: List[Dict[str, Any]] = []
        self.buffer_lock = threading.Lock()
        self.debounce_timer: Optional[threading.Timer] = None
        self.BATCH_THRESHOLD = int(self.config.get("batch_threshold", 8))
        self.DEBOUNCE_INTERVAL = float(self.config.get("debounce_seconds", 1.5))
        self.HEARTBEAT_INTERVAL = float(self.config.get("heartbeat_seconds", 15.0))

        # Track Cut operations from Clipboard so internal Cut+Paste isn't mislogged as Out
        self._cut_lock = threading.Lock()
        self._recent_cut_paths: Dict[str, float] = {}  # {norm_path: expire_monotonic}

        # VeraCrypt / dynamic volume state
        self._vc_lock = threading.Lock()
        self.initial_drives: Set[str] = set(w32.get_logical_drives())
        self.active_veracrypt_drives: Dict[str, str] = {}  # {drive_root: volume_label}

        # Dashboard update throttle
        self._dashboard_lock = threading.Lock()
        self._last_dashboard_write = 0.0

        # System Event Window (Safe Eject + Shutdown)
        self._enable_system_window = enable_system_window
        self._sys_window: Optional[w32.SystemEventWindow] = None

        if start_session:
            self._init_session()

    # -----------------------------------------------------------------------
    # Helpers
    # -----------------------------------------------------------------------
    def _get_timestamp(self) -> str:
        return datetime.now().strftime("%Y/%m/%d %H:%M:%S")

    def _norm(self, path: str) -> str:
        return os.path.normcase(os.path.normpath(path.rstrip("/\\")))

    def _should_ignore_path(self, target_path: str, watch_root: str) -> bool:
        """Component-based ignore filter (never falsely matches parent dev folders or substrings)."""
        try:
            rel = os.path.relpath(target_path, watch_root)
        except ValueError:
            rel = target_path

        if rel in (".", ""):
            return True

        parts = [p for p in rel.replace("\\", "/").split("/") if p and p != "."]
        if not parts:
            return True

        for part in parts:
            if part.lower() in self.ignored_dirs:
                return True

        # Ignore temporary/partial download extensions on files
        basename = parts[-1]
        _, ext = os.path.splitext(basename)
        if ext and ext.lower() in self.ignored_extensions:
            return True

        return False

    def _format_target(self, path: str, watch_root: Optional[str] = None, is_dir: bool = False) -> str:
        base = watch_root or self.root_dir
        try:
            rel_path = os.path.relpath(path, base).replace("\\", "/")
            if rel_path == ".":
                rel_path = ""
        except Exception:
            rel_path = path.replace("\\", "/")

        if is_dir or path.endswith(("\\", "/")):
            return (rel_path.rstrip("/") + "/") if rel_path else "./"
        return rel_path

    def _is_known_dir(self, path: str) -> bool:
        with self._tree_lock:
            return self._norm(path) in self._known_dirs

    def _remember_dir(self, path: str) -> None:
        with self._tree_lock:
            self._known_dirs.add(self._norm(path))

    def _forget_dir(self, path: str) -> None:
        norm_p = self._norm(path)
        prefix = norm_p + os.sep
        with self._tree_lock:
            self._known_dirs.discard(norm_p)
            for d in list(self._known_dirs):
                if d.startswith(prefix):
                    self._known_dirs.discard(d)

    def _format_duration(self, seconds: int) -> str:
        seconds = max(0, int(seconds))
        hours, rem = divmod(seconds, 3600)
        minutes, secs = divmod(rem, 60)
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"

    # -----------------------------------------------------------------------
    # Folder Tree & Dashboard
    # -----------------------------------------------------------------------
    def generate_folder_tree(self) -> None:
        """Scan folders safely and atomically write `USB_Logs/root.txt`."""
        with self._vc_lock:
            extra_vols = dict(self.active_veracrypt_drives)

        try:
            content, total_folders, known_dirs = self.tree_builder.build_and_write(
                output_file=self.root_tree_file,
                root_dir=self.root_dir,
                drive_letter=self.drive_letter,
                volume_info=self.volume_info,
                session_id=self.session_id,
                timestamp=self._get_timestamp(),
                extra_volumes=extra_vols,
            )
            with self._tree_lock:
                self._known_dirs = known_dirs
                self._last_tree_text = content
            self._print(f"[+] Da cap nhat cay thu muc vao {self.root_tree_file} ({total_folders} thu muc)")
        except Exception as e:
            self._print(f"[!] Loi ghi file root.txt: {e}")

    def regenerate_dashboard(self, force: bool = False) -> bool:
        """Generate self-contained offline HTML5 audit dashboard (`USB_Logs/dashboard.html`)."""
        if not self.config.get("generate_html_dashboard", True) and not force:
            return False

        now = time.monotonic()
        with self._dashboard_lock:
            if not force and (now - self._last_dashboard_write) < 3.0:
                return False
            self._last_dashboard_write = now

        try:
            state = self.state_store.load(default_device_name=self.volume_info)
            events = self.logger.read_recent_events(limit=2500)
            with self._tree_lock:
                tree_txt = self._last_tree_text
            if not tree_txt and os.path.exists(self.root_tree_file):
                try:
                    with open(self.root_tree_file, "r", encoding="utf-8") as f:
                        tree_txt = f.read()
                except Exception:
                    tree_txt = ""
            return generate_dashboard(self.dashboard_file, state, events, tree_txt)
        except Exception:
            return False

    # -----------------------------------------------------------------------
    # Session Lifecycle & Heartbeat
    # -----------------------------------------------------------------------
    def _init_session(self) -> None:
        """Recover any abruptly unclosed sessions and initialize the new USB session."""
        state = self.state_store.load(default_device_name=self.volume_info)

        # Recover previous unclosed sessions caused by sudden USB unplug / power loss
        for prev in state.get("sessions", []):
            if prev.get("status") != "Completed" or not prev.get("plug_out"):
                last_active = prev.get("last_heartbeat") or prev.get("plug_in")
                prev["plug_out"] = last_active
                try:
                    t_in = datetime.strptime(prev["plug_in"], "%Y/%m/%d %H:%M:%S")
                    t_out = datetime.strptime(last_active, "%Y/%m/%d %H:%M:%S")
                    dur = max(int((t_out - t_in).total_seconds()), 0)
                except Exception:
                    dur = 0
                prev["duration_seconds"] = dur
                prev["duration_formatted"] = self._format_duration(dur)
                prev["status"] = "Completed"
                prev["close_reason"] = prev.get("close_reason") or "ABRUPT_UNPLUG"

                sid = prev.get("session_id", "?")
                self.logger.write_session_banner(
                    title=f"SESSION #{sid} KẾT THÚC (RÚT USB ĐỘT NGỘT - ĐÃ HỒI CỨU)",
                    lines=[
                        f"SESSION #{sid} KẾT THÚC (RÚT USB) | PLUG-OUT: {prev['plug_out']} | THỜI LƯỢNG: {prev['duration_formatted']}",
                    ],
                    record={
                        "time": prev["plug_out"],
                        "session_id": sid,
                        "action": "Session",
                        "tag": "",
                        "summary": f"Session #{sid} recovered after abrupt unplug (Duration: {prev['duration_formatted']})",
                    },
                )

        state["device_name"] = self.volume_info
        if self.volume_serial:
            state["volume_serial"] = self.volume_serial
        state["total_plug_count"] = int(state.get("total_plug_count", 0)) + 1
        self.plug_count = state["total_plug_count"]
        self.session_id = len(state.get("sessions", [])) + 1
        self.session_start_time = datetime.now()
        ts = self._get_timestamp()

        current_session: Dict[str, Any] = {
            "session_id": self.session_id,
            "plug_in": ts,
            "last_heartbeat": ts,
            "plug_out": ts,
            "duration_seconds": 0,
            "duration_formatted": "00:00:00",
            "status": "Active",
            "drive": self.drive_letter or self.root_dir,
            "volume_info": self.volume_info,
            "host_name": self.host_name,
            "user_name": self.user_name,
            "os_version": self.os_version,
            "files_in": 0,
            "files_out": 0,
            "files_added": 0,
            "files_deleted": 0,
            "files_moved": 0,
            "files_modified": 0,
            "bytes_in": 0,
            "bytes_out": 0,
            "veracrypt_mounts": 0,
        }
        state.setdefault("sessions", []).append(current_session)
        self.state_store.save(state)

        self.logger.write_session_banner(
            title=f"SESSION #{self.session_id} — PLUG-IN ({ts})",
            lines=[
                f"SESSION #{self.session_id} | PLUG-IN: {ts} | DRIVE: [{self.drive_letter or self.root_dir}] ({self.volume_info})",
                f"MÁY CHỦ: {self.host_name} ({self.user_name} | {self.os_version}) | TỔNG SỐ LẦN CẮM: {self.plug_count} LẦN",
            ],
            record={
                "time": ts,
                "session_id": self.session_id,
                "action": "Session",
                "tag": "",
                "summary": f"Plug-in #{self.plug_count} on {self.host_name} ({self.user_name}) [{self.drive_letter or self.root_dir}]",
            },
        )

        self.generate_folder_tree()
        self.regenerate_dashboard(force=True)

        if self.config.get("alerts", {}).get("notify_on_plug_in", True):
            self.alerts.send_async(
                f"USB Plugged In (#{self.plug_count})",
                f"Drive: {self.drive_letter or self.root_dir} ({self.volume_info})\n"
                f"Host: {self.host_name} | User: {self.user_name}\nTime: {ts}",
            )

    def _update_heartbeat(self, mark_completed: bool = False, close_reason: Optional[str] = None) -> None:
        """Persist session heartbeat, duration, and counters atomically to `state.json`."""
        if not self.session_start_time:
            return
        now = datetime.now()
        dur = max(int((now - self.session_start_time).total_seconds()), 0)
        dur_str = self._format_duration(dur)
        ts = self._get_timestamp()

        with self._stats_lock:
            stats_snapshot = dict(self._session_stats)

        def _mutate(st: Dict[str, Any]) -> None:
            sessions = st.get("sessions", [])
            if not sessions:
                return
            target = None
            for s in reversed(sessions):
                if s.get("session_id") == self.session_id:
                    target = s
                    break
            if target is None:
                target = sessions[-1]
            target["last_heartbeat"] = ts
            target["plug_out"] = ts
            target["duration_seconds"] = dur
            target["duration_formatted"] = dur_str
            target["status"] = "Completed" if mark_completed else "Active"
            if close_reason:
                target["close_reason"] = close_reason
            target.update(stats_snapshot)

        try:
            self.state_store.update(_mutate, default_device_name=self.volume_info)
        except Exception:
            pass

    def _heartbeat_worker(self) -> None:
        """Interruptible periodic heartbeat preserving accurate plug-out timestamp."""
        while not self._stop_flag.wait(timeout=self.HEARTBEAT_INTERVAL):
            if not self.is_running:
                break
            self._update_heartbeat(mark_completed=False)

    def _cancel_all_watchers(self, wait_timeout: float = 0.6) -> None:
        """Cancel all pending ReadDirectoryChangesW I/O so owner threads close handles promptly."""
        with self._handles_lock:
            handles_snapshot = list(self.active_handles.items())
            threads_snapshot = list(self._watcher_threads.values())

        for _, h_dir in handles_snapshot:
            try:
                w32.kernel32.CancelIoEx(h_dir, None)
            except Exception:
                pass

        deadline = time.monotonic() + wait_timeout
        for t in threads_snapshot:
            remaining = deadline - time.monotonic()
            if remaining > 0 and t.is_alive() and t is not threading.current_thread():
                t.join(timeout=remaining)

    def close_session(self, reason: str = "NORMAL") -> None:
        """Gracefully close all watchers, flush pending logs, persist final stats, and release locks."""
        with self._close_lock:
            if self._closed:
                return
            self._closed = True
            self.is_running = False
            self._stop_flag.set()

        # Cancel debounce timer before final flush
        with self.buffer_lock:
            if self.debounce_timer:
                self.debounce_timer.cancel()
                self.debounce_timer = None

        # Cancel I/O on directory watchers FIRST (critical for Safe Eject!)
        self._cancel_all_watchers(wait_timeout=0.6)

        # Close hidden Win32 system event window
        if self._sys_window:
            try:
                self._sys_window.stop()
            except Exception:
                pass

        # Flush any buffered events while disk is still available
        try:
            self._flush_buffer_now()
        except Exception:
            pass

        if self.session_start_time:
            now = datetime.now()
            dur = max(int((now - self.session_start_time).total_seconds()), 0)
            dur_str = self._format_duration(dur)
            ts = self._get_timestamp()

            self._update_heartbeat(mark_completed=True, close_reason=reason)

            with self._stats_lock:
                st = dict(self._session_stats)

            summary_line = (
                f"THỐNG KÊ PHIÊN: In={st['files_in']} ({format_size(st['bytes_in'])}), "
                f"Out={st['files_out']} ({format_size(st['bytes_out'])}), "
                f"Add={st['files_added']}, Move={st['files_moved']}, Delete={st['files_deleted']}"
            )
            self.logger.write_session_banner(
                title=f"SESSION #{self.session_id} KẾT THÚC ({reason})",
                lines=[
                    f"SESSION #{self.session_id} KẾT THÚC ({reason}) | PLUG-OUT: {ts} | THỜI LƯỢNG: {dur_str}",
                    summary_line,
                ],
                record={
                    "time": ts,
                    "session_id": self.session_id,
                    "action": "Session",
                    "tag": "",
                    "summary": f"Session #{self.session_id} ended ({reason}) | Duration: {dur_str} | {summary_line}",
                },
            )
            self.regenerate_dashboard(force=True)

        # Release Win32 synchronization handles
        if self.stop_event_handle:
            try:
                w32.kernel32.CloseHandle(self.stop_event_handle)
            except Exception:
                pass
            self.stop_event_handle = None

        if self.instance_mutex:
            try:
                w32.kernel32.CloseHandle(self.instance_mutex)
            except Exception:
                pass
            self.instance_mutex = None

    # -----------------------------------------------------------------------
    # Event Buffer, Smart Move Pairing, Deduplication & Batching
    # -----------------------------------------------------------------------
    def log_entry(
        self,
        action: str,
        target_path: str,
        extra_info: str = "",
        tag: str = "",
        watch_root: Optional[str] = None,
        is_dir: Optional[bool] = None,
    ) -> None:
        """Queue a file system or clipboard event into the smart debounce buffer."""
        w_root = watch_root or self.root_dir
        clean_path = target_path.rstrip("/\\")
        if self._should_ignore_path(clean_path, w_root):
            return

        if is_dir is None:
            if target_path.endswith(("/", "\\")):
                is_dir = True
            elif os.path.exists(clean_path):
                is_dir = os.path.isdir(clean_path)
            else:
                is_dir = self._is_known_dir(clean_path)

        if is_dir and action in ("Add", "In"):
            self._remember_dir(clean_path)

        size_bytes: Optional[int] = None
        if not is_dir and self.config.get("track_file_size", True):
            if action == "Move" and extra_info:
                size_bytes = safe_file_size(extra_info)
            elif action in ("In", "Out", "Add", "Modify"):
                size_bytes = safe_file_size(clean_path)

        sha256_hex: Optional[str] = None
        if (
            action == "Out"
            and not is_dir
            and self.config.get("forensic_sha256_on_out", False)
        ):
            max_hash_bytes = int(self.config.get("max_hash_size_mb", 50)) * 1024 * 1024
            sha256_hex = compute_sha256(clean_path, max_bytes=max_hash_bytes)

        with self.buffer_lock:
            self.event_buffer.append(
                {
                    "time": self._get_timestamp(),
                    "action": action,
                    "tag": tag,
                    "watch_root": w_root,
                    "path": clean_path,
                    "extra": extra_info.rstrip("/\\") if extra_info else "",
                    "is_dir": bool(is_dir),
                    "size": size_bytes,
                    "sha256": sha256_hex,
                }
            )
            if self.is_running:
                if self.debounce_timer:
                    self.debounce_timer.cancel()
                self.debounce_timer = threading.Timer(self.DEBOUNCE_INTERVAL, self._flush_buffer_now)
                self.debounce_timer.daemon = True
                self.debounce_timer.start()

    def _increment_stat(self, action: str, count: int = 1, size_bytes: int = 0) -> None:
        with self._stats_lock:
            if action == "In":
                self._session_stats["files_in"] += count
                self._session_stats["bytes_in"] += size_bytes
            elif action == "Out":
                self._session_stats["files_out"] += count
                self._session_stats["bytes_out"] += size_bytes
            elif action == "Add":
                self._session_stats["files_added"] += count
            elif action == "Delete":
                self._session_stats["files_deleted"] += count
            elif action == "Move":
                self._session_stats["files_moved"] += count
            elif action == "Modify":
                self._session_stats["files_modified"] += count

    def _consume_recent_cut(self, path: str) -> bool:
        norm_p = self._norm(path)
        now = time.monotonic()
        with self._cut_lock:
            # Prune expired entries
            expired = [k for k, exp in self._recent_cut_paths.items() if exp < now]
            for k in expired:
                del self._recent_cut_paths[k]
            if norm_p in self._recent_cut_paths:
                del self._recent_cut_paths[norm_p]
                return True
        return False

    def _flush_buffer_now(self) -> None:
        """Deduplicate, pair FAT32 moves, aggregate batches, write logs, and refresh tree/dashboard."""
        with self.buffer_lock:
            events = list(self.event_buffer)
            self.event_buffer.clear()

        if not events:
            return

        # 1. Deduplicate redundant Modify events (for both USB and VeraCrypt)
        added_keys = {(ev["tag"], self._norm(ev["path"])) for ev in events if ev["action"] in ("In", "Add")}
        seen_modifies: Set[Tuple[str, str]] = set()
        filtered: List[Dict[str, Any]] = []

        for ev in events:
            key = (ev["tag"], self._norm(ev["path"]))
            if ev["action"] == "Modify":
                if key in added_keys or key in seen_modifies:
                    continue
                seen_modifies.add(key)
            filtered.append(ev)
        events = filtered

        # 2. Smart Move Pairing (FAT32 Cut-Paste: Delete + In/Add with same basename & same volume tag)
        deletes = [e for e in events if e["action"] == "Delete"]
        adds_or_ins = [e for e in events if e["action"] in ("In", "Add")]

        paired_deletes: Set[int] = set()
        paired_adds: Set[int] = set()
        move_events: List[Dict[str, Any]] = []

        for d_ev in deletes:
            d_name = os.path.basename(d_ev["path"])
            if not d_name:
                continue
            for a_ev in adds_or_ins:
                if id(a_ev) in paired_adds:
                    continue
                if d_ev["tag"] != a_ev["tag"] or d_ev["watch_root"] != a_ev["watch_root"]:
                    continue
                a_name = os.path.basename(a_ev["path"])
                if d_name.lower() == a_name.lower() and self._norm(d_ev["path"]) != self._norm(a_ev["path"]):
                    paired_deletes.add(id(d_ev))
                    paired_adds.add(id(a_ev))
                    move_events.append(
                        {
                            "time": a_ev["time"],
                            "action": "Move",
                            "tag": a_ev["tag"],
                            "watch_root": a_ev["watch_root"],
                            "path": d_ev["path"],
                            "extra": a_ev["path"],
                            "is_dir": d_ev["is_dir"] or a_ev["is_dir"],
                            "size": a_ev.get("size"),
                            "sha256": None,
                        }
                    )
                    break

        if move_events:
            events = [
                e for e in events if id(e) not in paired_deletes and id(e) not in paired_adds
            ] + move_events

        # 3. Correlate unpaired Deletes that were preceded by Clipboard Cut -> Moved Out to Host PC!
        cut_out_events: List[Dict[str, Any]] = []
        for ev in events:
            if ev["action"] == "Delete" and self._consume_recent_cut(ev["path"]):
                cut_out_events.append(
                    {
                        "time": ev["time"],
                        "action": "Out",
                        "tag": ev["tag"],
                        "watch_root": ev["watch_root"],
                        "path": ev["path"],
                        "extra": "",
                        "is_dir": ev["is_dir"],
                        "size": ev.get("size"),
                        "sha256": None,
                    }
                )
        if cut_out_events:
            events.extend(cut_out_events)

        # 4. Group by (tag, action, watch_root, parent_folder)
        groups: Dict[Tuple[str, str, str, str], List[Dict[str, Any]]] = defaultdict(list)
        for ev in events:
            folder = os.path.dirname(ev["path"])
            groups[(ev["tag"], ev["action"], ev["watch_root"], folder)].append(ev)

        has_folder_change = False
        batch_out_count = 0

        for (tag, action, watch_root, folder), item_list in groups.items():
            prefix_str = f"{tag} " if tag else ""
            folder_formatted = self._format_target(folder, watch_root=watch_root, is_dir=True) if folder else "./"

            # Update known_dirs tracking & check folder changes
            for item in item_list:
                if item["is_dir"] or self._is_known_dir(item["path"]):
                    item["is_dir"] = True
                    has_folder_change = True
                    if action in ("Add", "In"):
                        self._remember_dir(item["path"])
                    elif action == "Delete":
                        self._forget_dir(item["path"])
                    elif action == "Move" and item.get("extra"):
                        self._forget_dir(item["path"])
                        self._remember_dir(item["extra"])

            if action == "Out":
                batch_out_count += len(item_list)

            # Batch aggregation when exceeding threshold
            if len(item_list) > self.BATCH_THRESHOLD:
                ts = item_list[0]["time"]
                ext_counts: Dict[str, int] = defaultdict(int)
                total_bytes = 0
                for item in item_list:
                    _, ext = os.path.splitext(item["path"])
                    ext_key = ext.lower() if ext else "no-ext"
                    ext_counts[ext_key] += 1
                    if item.get("size"):
                        total_bytes += int(item["size"])

                top_exts = sorted(
                    ((k, v) for k, v in ext_counts.items() if k != "no-ext"),
                    key=lambda kv: kv[1],
                    reverse=True,
                )[:3]
                ext_str = ", ".join(k for k, _ in top_exts) if top_exts else "mixed"
                size_human = format_size(total_bytes) if total_bytes > 0 else ""
                size_suffix = f" [{size_human}]" if size_human else ""

                summary_text = f"{folder_formatted} and {len(item_list)} items ({ext_str}){size_suffix}"
                txt_line = f"{ts} {prefix_str}{action} {summary_text}"
                self._increment_stat(action, count=len(item_list), size_bytes=total_bytes)
                self.logger.write_event(
                    txt_line,
                    {
                        "time": ts,
                        "session_id": self.session_id,
                        "action": action,
                        "tag": tag,
                        "target": folder_formatted,
                        "count": len(item_list),
                        "size_bytes": total_bytes if total_bytes > 0 else None,
                        "size_human": size_human,
                        "summary": summary_text,
                    },
                )
            else:
                for item in item_list:
                    ts = item["time"]
                    is_dir = bool(item["is_dir"])
                    formatted = self._format_target(item["path"], watch_root=watch_root, is_dir=is_dir)
                    size_bytes = item.get("size")
                    size_human = format_size(size_bytes) if size_bytes is not None else ""
                    sha256_hex = item.get("sha256")
                    meta_parts = []
                    if size_human:
                        meta_parts.append(size_human)
                    if sha256_hex:
                        meta_parts.append(f"sha256:{sha256_hex[:12]}")
                    meta_suffix = f" [{', '.join(meta_parts)}]" if meta_parts else ""

                    dest_formatted = ""
                    if action == "Move" and item.get("extra"):
                        extra_p = item["extra"]
                        if not is_dir and os.path.basename(item["path"]).lower() == os.path.basename(extra_p).lower():
                            dest_dir = os.path.dirname(extra_p)
                            dest_formatted = self._format_target(dest_dir, watch_root=watch_root, is_dir=True)
                        else:
                            dest_formatted = self._format_target(extra_p, watch_root=watch_root, is_dir=is_dir)
                        txt_line = f"{ts} {prefix_str}Move {formatted} to {dest_formatted}{meta_suffix}"
                    else:
                        txt_line = f"{ts} {prefix_str}{action} {formatted}{meta_suffix}"

                    self._increment_stat(action, count=1, size_bytes=int(size_bytes or 0))
                    self.logger.write_event(
                        txt_line,
                        {
                            "time": ts,
                            "session_id": self.session_id,
                            "action": action,
                            "tag": tag,
                            "target": formatted,
                            "dest": dest_formatted,
                            "is_dir": is_dir,
                            "count": 1,
                            "size_bytes": size_bytes,
                            "size_human": size_human,
                            "sha256": sha256_hex,
                        },
                    )

        # Alert on mass copy-out anomaly if configured
        mass_out_threshold = int(self.config.get("alerts", {}).get("notify_on_mass_out_threshold", 20))
        if mass_out_threshold > 0 and batch_out_count >= mass_out_threshold:
            self.alerts.send_async(
                f"Mass Copy-Out Alert ({batch_out_count} items)",
                f"Host: {self.host_name} ({self.user_name})\nDrive: {self.drive_letter or self.root_dir}",
            )

        if has_folder_change:
            self.generate_folder_tree()

        self._update_heartbeat(mark_completed=False)
        self.regenerate_dashboard(force=False)

    # -----------------------------------------------------------------------
    # Background Workers
    # -----------------------------------------------------------------------
    def _watch_directory_events(self, watch_path: str, tag: str = "") -> None:
        """Zero-polling Windows Kernel worker using `kernel32.ReadDirectoryChangesW`.

        Owns `h_dir` exclusively and closes it once in `finally` to prevent double-CloseHandle.
        """
        h_dir = w32.open_directory_handle(watch_path)
        if not h_dir:
            self._print(f"[!] Khong the mo handle giam sat cho {watch_path}")
            return

        with self._handles_lock:
            self.active_handles[watch_path] = h_dir

        buf_size = 65536
        buf = ctypes.create_string_buffer(buf_size)
        bytes_ret = wintypes.DWORD()
        flags = (
            w32.FILE_NOTIFY_CHANGE_FILE_NAME
            | w32.FILE_NOTIFY_CHANGE_DIR_NAME
            | w32.FILE_NOTIFY_CHANGE_SIZE
            | w32.FILE_NOTIFY_CHANGE_LAST_WRITE
        )
        old_rename_name: Optional[str] = None

        try:
            while self.is_running:
                success = w32.kernel32.ReadDirectoryChangesW(
                    h_dir,
                    buf,
                    buf_size,
                    True,
                    flags,
                    ctypes.byref(bytes_ret),
                    None,
                    None,
                )

                if not success:
                    err = ctypes.get_last_error()
                    if err == w32.ERROR_NOTIFY_ENUM_DIR and self.is_running:
                        # Kernel buffer overflow during massive bursts — recover gracefully!
                        ts = self._get_timestamp()
                        self.logger.write_event(
                            f"{ts} [Warning] Event buffer overflow on {watch_path} — refreshed folder tree",
                            {
                                "time": ts,
                                "session_id": self.session_id,
                                "action": "Session",
                                "tag": tag,
                                "summary": f"Buffer overflow on {watch_path} (high I/O burst) — recovered",
                            },
                        )
                        self.generate_folder_tree()
                        continue
                    break

                if bytes_ret.value == 0:
                    continue

                offset = 0
                while offset < bytes_ret.value:
                    next_offset = int.from_bytes(buf[offset : offset + 4], byteorder="little")
                    action_code = int.from_bytes(buf[offset + 4 : offset + 8], byteorder="little")
                    fn_len = int.from_bytes(buf[offset + 8 : offset + 12], byteorder="little")
                    rel_name = buf[offset + 12 : offset + 12 + fn_len].decode("utf-16le", errors="replace")
                    full_path = os.path.join(watch_path, rel_name)

                    if action_code == 1:  # FILE_ACTION_ADDED
                        is_dir = os.path.isdir(full_path) if os.path.exists(full_path) else False
                        act = "Add" if is_dir else "In"
                        self.log_entry(act, full_path, tag=tag, watch_root=watch_path, is_dir=is_dir)
                    elif action_code == 2:  # FILE_ACTION_REMOVED
                        was_dir = self._is_known_dir(full_path)
                        self.log_entry("Delete", full_path, tag=tag, watch_root=watch_path, is_dir=was_dir)
                    elif action_code == 3:  # FILE_ACTION_MODIFIED
                        if os.path.isfile(full_path):
                            self.log_entry("Modify", full_path, tag=tag, watch_root=watch_path, is_dir=False)
                    elif action_code == 4:  # FILE_ACTION_RENAMED_OLD_NAME
                        old_rename_name = full_path
                    elif action_code == 5:  # FILE_ACTION_RENAMED_NEW_NAME
                        is_dir = os.path.isdir(full_path) if os.path.exists(full_path) else self._is_known_dir(old_rename_name or "")
                        if old_rename_name:
                            self.log_entry(
                                "Move",
                                old_rename_name,
                                extra_info=full_path,
                                tag=tag,
                                watch_root=watch_path,
                                is_dir=is_dir,
                            )
                            old_rename_name = None
                        else:
                            act = "Add" if is_dir else "In"
                            self.log_entry(act, full_path, tag=tag, watch_root=watch_path, is_dir=is_dir)

                    if next_offset == 0:
                        break
                    offset += next_offset
        finally:
            with self._handles_lock:
                if self.active_handles.get(watch_path) == h_dir:
                    del self.active_handles[watch_path]
                if self._watcher_threads.get(watch_path) is threading.current_thread():
                    del self._watcher_threads[watch_path]
            try:
                w32.kernel32.CloseHandle(h_dir)
            except Exception:
                pass

    def _path_under_root(self, fpath: str, root: str) -> bool:
        try:
            f_norm = os.path.normcase(os.path.abspath(fpath))
            r_norm = os.path.normcase(os.path.abspath(root))
            if not r_norm.endswith(os.sep):
                r_norm += os.sep
            return f_norm.startswith(r_norm)
        except Exception:
            return False

    def _listen_clipboard_out(self) -> None:
        """Zero-contention Clipboard Out listener using `GetClipboardSequenceNumber`."""
        last_seq = w32.get_clipboard_sequence_number()
        while not self._stop_flag.wait(timeout=0.5):
            if not self.is_running:
                break
            try:
                seq = w32.get_clipboard_sequence_number()
                if seq == last_seq or seq == 0:
                    continue
                last_seq = seq

                files, is_cut = w32.read_clipboard_files()
                if not files:
                    continue

                with self._vc_lock:
                    vc_drives = list(self.active_veracrypt_drives.keys())

                now = time.monotonic()
                for fpath in files:
                    matched_root: Optional[str] = None
                    matched_tag = ""
                    if self._path_under_root(fpath, self.root_dir):
                        matched_root = self.root_dir
                    else:
                        for vc_d in vc_drives:
                            if self._path_under_root(fpath, vc_d):
                                matched_root = vc_d
                                matched_tag = f"[VeraCrypt-{vc_d.rstrip(chr(92))}]"
                                break

                    if not matched_root:
                        continue

                    if is_cut:
                        # Defer: if pasted inside USB -> Move; if pasted onto PC -> Delete + Out!
                        with self._cut_lock:
                            self._recent_cut_paths[self._norm(fpath)] = now + 60.0
                    else:
                        is_dir = os.path.isdir(fpath) if os.path.exists(fpath) else False
                        self.log_entry("Out", fpath, tag=matched_tag, watch_root=matched_root, is_dir=is_dir)
            except Exception:
                pass

    def _monitor_veracrypt_lifecycle(self) -> None:
        """Accurately detect mounted/unmounted VeraCrypt volumes via `QueryDosDeviceW`."""
        monitor_all = bool(self.config.get("monitor_all_new_drives", False))
        while not self._stop_flag.wait(timeout=2.0):
            if not self.is_running:
                break
            try:
                curr_logical = set(w32.get_logical_drives())

                # 1. Detect newly mounted volumes
                for d in sorted(curr_logical):
                    if d in self.initial_drives:
                        continue
                    if os.path.normcase(d) == os.path.normcase(self.root_dir):
                        continue

                    with self._vc_lock:
                        already_tracked = d in self.active_veracrypt_drives
                    if already_tracked or not os.path.exists(d):
                        continue

                    is_vc = w32.is_veracrypt_drive(d)
                    if not is_vc:
                        if not monitor_all:
                            # Skip non-VeraCrypt drives (e.g. ISOs, network mounts, unrelated USBs)
                            continue
                        dtype = w32.get_drive_type(d)
                        if dtype in (w32.DRIVE_CDROM, w32.DRIVE_REMOTE, w32.DRIVE_UNKNOWN):
                            continue

                    v_label, _, _ = w32.get_volume_info(d)
                    tag_prefix = "VeraCrypt" if is_vc else "Volume"
                    drive_short = d.rstrip("\\")
                    ts = self._get_timestamp()
                    mount_txt = f"{ts} [{tag_prefix}] Đã MOUNT Container thành ổ đĩa [{drive_short}] ({v_label})"
                    self.logger.write_event(
                        mount_txt,
                        {
                            "time": ts,
                            "session_id": self.session_id,
                            "action": "VeraCrypt",
                            "tag": f"[{tag_prefix}-{drive_short}]",
                            "target": f"{drive_short}/",
                            "summary": f"Mounted [{drive_short}] ({v_label})",
                        },
                    )

                    with self._stats_lock:
                        self._session_stats["veracrypt_mounts"] += 1

                    tag = f"[{tag_prefix}-{drive_short}]"
                    t_vc = threading.Thread(
                        target=self._watch_directory_events,
                        args=(d, tag),
                        daemon=True,
                        name=f"Watch-{drive_short}",
                    )
                    with self._handles_lock:
                        self._watcher_threads[d] = t_vc
                    with self._vc_lock:
                        self.active_veracrypt_drives[d] = v_label
                    t_vc.start()

                    self.generate_folder_tree()
                    self.regenerate_dashboard(force=False)

                    if self.config.get("alerts", {}).get("notify_on_veracrypt", True):
                        self.alerts.send_async(
                            f"VeraCrypt Volume Mounted [{drive_short}]",
                            f"Volume: {v_label}\nHost: {self.host_name} ({self.user_name})\nTime: {ts}",
                        )

                # 2. Detect unmounted volumes
                with self._vc_lock:
                    tracked_drives = list(self.active_veracrypt_drives.keys())

                for d in tracked_drives:
                    if d not in curr_logical or not os.path.exists(d):
                        drive_short = d.rstrip("\\")
                        ts = self._get_timestamp()
                        unmount_txt = f"{ts} [VeraCrypt] Đã UNMOUNT Container khỏi ổ đĩa [{drive_short}]"
                        self.logger.write_event(
                            unmount_txt,
                            {
                                "time": ts,
                                "session_id": self.session_id,
                                "action": "VeraCrypt",
                                "tag": f"[VeraCrypt-{drive_short}]",
                                "target": f"{drive_short}/",
                                "summary": f"Unmounted [{drive_short}]",
                            },
                        )

                        # Cancel pending I/O ONLY (owner thread closes the handle safely!)
                        with self._handles_lock:
                            h_dir = self.active_handles.get(d)
                        if h_dir:
                            try:
                                w32.kernel32.CancelIoEx(h_dir, None)
                            except Exception:
                                pass

                        with self._vc_lock:
                            self.active_veracrypt_drives.pop(d, None)
                        self.generate_folder_tree()
                        self.regenerate_dashboard(force=False)
            except Exception:
                pass

    # -----------------------------------------------------------------------
    # Main Run Loop
    # -----------------------------------------------------------------------
    def _handle_safe_eject(self, reason: str) -> None:
        self._print(f"[*] Nhan tin hieu Windows ({reason}) — dang nha handle va dong phien an toan...")
        self.close_session(reason=reason)

    def _handle_shutdown(self) -> None:
        self._print("[*] Windows dang tat/dang xuat — dang luu phien lam viec...")
        self.close_session(reason="WINDOWS_SHUTDOWN")

    def run(self) -> None:
        """Start all monitoring threads and block until USB unplug, Safe Eject, Shutdown, or `--stop`."""
        self._print(f"[*] USB Monitor v{__version__} — Dang theo doi: {self.root_dir} (Event-Driven Zero-Polling)")

        # Hidden Win32 window for Safe Eject & Windows Shutdown
        if self._enable_system_window and self.drive_letter:
            self._sys_window = w32.SystemEventWindow(
                drive_letter=self.drive_letter,
                on_safe_eject=self._handle_safe_eject,
                on_shutdown=self._handle_shutdown,
            )
            self._sys_window.start(watch_path=self.root_dir)

        if self.config.get("track_clipboard_out", True):
            t_clip = threading.Thread(target=self._listen_clipboard_out, daemon=True, name="ClipboardOut")
            t_clip.start()

        if self.config.get("track_veracrypt", True):
            t_vc = threading.Thread(target=self._monitor_veracrypt_lifecycle, daemon=True, name="VeraCryptLifecycle")
            t_vc.start()

        t_main_watch = threading.Thread(
            target=self._watch_directory_events,
            args=(self.root_dir, ""),
            daemon=True,
            name="Watch-USB",
        )
        with self._handles_lock:
            self._watcher_threads[self.root_dir] = t_main_watch
        t_main_watch.start()

        t_heartbeat = threading.Thread(target=self._heartbeat_worker, daemon=True, name="Heartbeat")
        t_heartbeat.start()

        close_reason = "NORMAL"
        while not self._stop_flag.wait(timeout=0.5):
            if not self.is_running:
                break
            # Check graceful IPC stop event (`USB_Monitor.exe --stop`)
            if self.stop_event_handle:
                if w32.kernel32.WaitForSingleObject(self.stop_event_handle, 0) == w32.WAIT_OBJECT_0:
                    self._print("[*] Nhan lenh dung an toan (--stop).")
                    close_reason = "STOP_SIGNAL"
                    break
            # Check physical drive presence
            if not os.path.exists(self.root_dir):
                self._print(f"[-] O dia {self.root_dir} da bi ngat ket noi.")
                close_reason = "DISCONNECTED"
                break

        self.close_session(reason=close_reason)
