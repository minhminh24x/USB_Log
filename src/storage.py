"""Thread-safe atomic storage, multi-format log writer, log rotation, and forensic hashing."""

import hashlib
import json
import os
import shutil
import threading
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional


def format_size(num_bytes: Optional[int]) -> str:
    """Format byte count into a concise human-readable string."""
    if num_bytes is None or num_bytes < 0:
        return ""
    units = ("B", "KB", "MB", "GB", "TB")
    size = float(num_bytes)
    for unit in units:
        if size < 1024.0 or unit == units[-1]:
            if unit == "B":
                return f"{int(size)} B"
            return f"{size:.2f} {unit}"
        size /= 1024.0
    return f"{size:.2f} TB"


def safe_file_size(path: str) -> Optional[int]:
    try:
        if os.path.isfile(path):
            return os.path.getsize(path)
    except Exception:
        pass
    return None


def compute_sha256(path: str, max_bytes: int = 50 * 1024 * 1024) -> Optional[str]:
    """Compute SHA-256 hex digest of a file if within `max_bytes`."""
    try:
        if not os.path.isfile(path):
            return None
        size = os.path.getsize(path)
        if size > max_bytes:
            return None
        h = hashlib.sha256()
        with open(path, "rb") as f:
            while True:
                chunk = f.read(65536)
                if not chunk:
                    break
                h.update(chunk)
        return h.hexdigest()
    except Exception:
        return None


def atomic_write_text(path: str, content: str) -> bool:
    """Write text atomically using a temporary file and `os.replace`."""
    tmp_path = f"{path}.tmp.{os.getpid()}.{threading.get_ident()}"
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(tmp_path, "w", encoding="utf-8") as f:
            f.write(content)
            f.flush()
            try:
                os.fsync(f.fileno())
            except Exception:
                pass
        os.replace(tmp_path, path)
        return True
    except Exception:
        try:
            if os.path.exists(tmp_path):
                os.remove(tmp_path)
        except Exception:
            pass
        return False


class AtomicStateStore:
    """Thread-safe JSON state storage with atomic writes and `.bak` corruption recovery."""

    def __init__(self, state_file: str):
        self.state_file = state_file
        self.backup_file = state_file + ".bak"
        self._lock = threading.RLock()

    def load(self, default_device_name: str = "USB_STORAGE") -> Dict[str, Any]:
        with self._lock:
            for candidate in (self.state_file, self.backup_file):
                if os.path.exists(candidate):
                    try:
                        with open(candidate, "r", encoding="utf-8") as f:
                            data = json.load(f)
                        if isinstance(data, dict):
                            # Backwards compatibility if an old script wrote "history" instead of "sessions"
                            if "sessions" not in data and isinstance(data.get("history"), list):
                                data["sessions"] = data.pop("history")
                            data.setdefault("device_name", default_device_name)
                            data.setdefault("total_plug_count", len(data.get("sessions", [])))
                            data.setdefault("sessions", [])
                            return data
                    except Exception:
                        continue
            return {
                "device_name": default_device_name,
                "total_plug_count": 0,
                "sessions": [],
            }

    def save(self, state: Dict[str, Any]) -> bool:
        with self._lock:
            payload = json.dumps(state, ensure_ascii=False, indent=2)
            # Keep previous good file as .bak before replacing
            if os.path.exists(self.state_file):
                try:
                    shutil.copy2(self.state_file, self.backup_file)
                except Exception:
                    pass
            return atomic_write_text(self.state_file, payload)

    def update(self, mutator: Callable[[Dict[str, Any]], None], default_device_name: str = "USB_STORAGE") -> Dict[str, Any]:
        with self._lock:
            state = self.load(default_device_name=default_device_name)
            mutator(state)
            self.save(state)
            return state


class MultiFormatLogger:
    """Thread-safe append logger writing synchronized TXT, Markdown, and JSONL logs with rotation."""

    def __init__(
        self,
        logs_dir: str,
        max_log_size_mb: int = 10,
        printer: Optional[Callable[[str], None]] = None,
    ):
        self.logs_dir = logs_dir
        self.txt_file = os.path.join(logs_dir, "log_history.txt")
        self.md_file = os.path.join(logs_dir, "log_history.md")
        self.jsonl_file = os.path.join(logs_dir, "log_history.jsonl")
        self.max_bytes = max(1, int(max_log_size_mb)) * 1024 * 1024
        self._printer = printer
        self._lock = threading.Lock()
        os.makedirs(self.logs_dir, exist_ok=True)

    def _rotate_if_needed(self, file_path: str) -> None:
        try:
            if os.path.exists(file_path) and os.path.getsize(file_path) >= self.max_bytes:
                ts = datetime.now().strftime("%Y%m%d_%H%M%S")
                base, ext = os.path.splitext(file_path)
                archived = f"{base}_{ts}{ext}"
                os.replace(file_path, archived)
        except Exception:
            pass

    def write_session_banner(self, title: str, lines: List[str], record: Optional[Dict[str, Any]] = None) -> None:
        """Write a prominent session start/end banner to TXT, MD, and JSONL."""
        border = "=" * 80
        txt_block = f"\n{border}\n" + "\n".join(lines) + f"\n{border}\n"
        md_block = (
            f"\n---\n\n### {title}\n\n"
            + "\n".join(f"- **{line}**" for line in lines)
            + "\n\n"
        )
        with self._lock:
            self._append_txt(txt_block)
            self._append_md(md_block)
            if record:
                self._append_jsonl(record)
        if self._printer:
            self._printer(txt_block)

    def write_event(self, txt_line: str, record: Dict[str, Any]) -> None:
        """Write a single file or system event to TXT, MD, and JSONL."""
        action = record.get("action", "Info")
        tag = record.get("tag", "")
        ts = record.get("time", "")
        target = record.get("target", "")
        dest = record.get("dest", "")
        size_str = record.get("size_human", "")
        sha256_short = (record.get("sha256") or "")[:12]
        summary = record.get("summary", "")

        badge = f"`{tag} {action}`" if tag else f"`{action}`"
        if summary:
            md_line = f"- `{ts}` {badge} {summary}\n"
        elif action == "Move" and dest:
            md_line = f"- `{ts}` {badge} `{target}` -> `{dest}`"
            if size_str:
                md_line += f" *({size_str})*"
            md_line += "\n"
        else:
            md_line = f"- `{ts}` {badge} `{target}`"
            extras = []
            if size_str:
                extras.append(size_str)
            if sha256_short:
                extras.append(f"sha256:{sha256_short}")
            if extras:
                md_line += f" *({', '.join(extras)})*"
            md_line += "\n"

        with self._lock:
            self._append_txt(txt_line + "\n")
            self._append_md(md_line)
            self._append_jsonl(record)

        if self._printer:
            self._printer(txt_line)

    def read_recent_events(self, limit: int = 2000) -> List[Dict[str, Any]]:
        """Read the most recent structured events from `log_history.jsonl`."""
        events: List[Dict[str, Any]] = []
        with self._lock:
            if not os.path.exists(self.jsonl_file):
                return events
            try:
                with open(self.jsonl_file, "r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if not line:
                            continue
                        try:
                            obj = json.loads(line)
                            if isinstance(obj, dict):
                                events.append(obj)
                        except Exception:
                            continue
            except Exception:
                return events
        if len(events) > limit:
            return events[-limit:]
        return events

    def _append_txt(self, content: str) -> None:
        try:
            self._rotate_if_needed(self.txt_file)
            with open(self.txt_file, "a", encoding="utf-8") as f:
                f.write(content)
        except Exception as e:
            if self._printer:
                self._printer(f"[!] Loi ghi log txt: {e}")

    def _append_md(self, content: str) -> None:
        try:
            self._rotate_if_needed(self.md_file)
            is_new = not os.path.exists(self.md_file) or os.path.getsize(self.md_file) == 0
            with open(self.md_file, "a", encoding="utf-8") as f:
                if is_new:
                    f.write("# USB Activity Log History\n\n")
                f.write(content)
        except Exception as e:
            if self._printer:
                self._printer(f"[!] Loi ghi log md: {e}")

    def _append_jsonl(self, record: Dict[str, Any]) -> None:
        try:
            self._rotate_if_needed(self.jsonl_file)
            with open(self.jsonl_file, "a", encoding="utf-8") as f:
                f.write(json.dumps(record, ensure_ascii=False) + "\n")
        except Exception as e:
            if self._printer:
                self._printer(f"[!] Loi ghi log jsonl: {e}")
