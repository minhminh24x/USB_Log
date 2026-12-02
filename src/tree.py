"""Safe folder-only ASCII directory tree builder with symlink loop protection."""

import os
from typing import Dict, Iterable, List, Set, Tuple

from .storage import atomic_write_text


class FolderTreeBuilder:
    """Generates `root.txt` folder hierarchy snapshot and tracks known directory paths."""

    def __init__(self, ignored_dirs: Iterable[str], max_depth: int = 12):
        self.ignored_dirs: Set[str] = {d.lower() for d in ignored_dirs}
        self.max_depth = max_depth

    def _should_ignore(self, dir_name: str) -> bool:
        d_lower = dir_name.lower()
        return d_lower in self.ignored_dirs or d_lower.startswith(".")

    def scan(self, root_dir: str) -> Tuple[List[str], Set[str]]:
        """Return `(ascii_tree_lines, normalized_known_dir_paths)` safely without following symlinks."""
        known_dirs: Set[str] = set()

        def _walk(current_dir: str, prefix: str, depth: int) -> List[str]:
            lines: List[str] = []
            if depth > self.max_depth:
                return lines
            try:
                entries = sorted(
                    d
                    for d in os.listdir(current_dir)
                    if not self._should_ignore(d)
                    and os.path.isdir(os.path.join(current_dir, d))
                    and not os.path.islink(os.path.join(current_dir, d))
                )
            except Exception:
                return lines

            count = len(entries)
            for idx, entry in enumerate(entries):
                is_last = idx == count - 1
                connector = "└── " if is_last else "├── "
                lines.append(f"{prefix}{connector}{entry}/")
                sub_path = os.path.join(current_dir, entry)
                known_dirs.add(os.path.normcase(os.path.normpath(sub_path)))
                sub_prefix = prefix + ("    " if is_last else "│   ")
                lines.extend(_walk(sub_path, sub_prefix, depth + 1))
            return lines

        tree_lines = _walk(root_dir, "", 1)
        return tree_lines, known_dirs

    def build_and_write(
        self,
        output_file: str,
        root_dir: str,
        drive_letter: str,
        volume_info: str,
        session_id: int,
        timestamp: str,
        extra_volumes: Dict[str, str],
    ) -> Tuple[str, int, Set[str]]:
        """Generate folder tree text for primary USB + active VeraCrypt volumes and atomically write it."""
        tree_lines, known_dirs = self.scan(root_dir)
        total_folders = len(tree_lines)

        drive_display = drive_letter if drive_letter else root_dir
        if not drive_display.endswith(("\\", "/")):
            drive_display += "/"

        header = [
            "=" * 80,
            "CÂY THƯ MỤC USB (CHỈ HIỂN THỊ FOLDER)",
            f"CẬP NHẬT LẦN CUỐI: {timestamp} | PHIÊN CẮM: #{session_id}",
            f"Ổ ĐĨA: {drive_letter or root_dir} ({volume_info}) | TỔNG SỐ THƯ MỤC: {total_folders}",
            "=" * 80,
            "",
            drive_display.replace("\\", "/"),
        ]
        content = "\n".join(header + tree_lines) + "\n"

        for vc_drive in sorted(extra_volumes.keys()):
            if os.path.exists(vc_drive):
                vc_label = extra_volumes[vc_drive]
                vc_lines, vc_dirs = self.scan(vc_drive)
                known_dirs.update(vc_dirs)
                header_vc = [
                    "",
                    "-" * 80,
                    f"VÙNG MÃ HÓA VERACRYPT [{vc_drive.rstrip(chr(92))}] ({vc_label}) - {len(vc_lines)} THƯ MỤC",
                    "-" * 80,
                    vc_drive.replace("\\", "/"),
                ]
                content += "\n".join(header_vc + vc_lines) + "\n"

        atomic_write_text(output_file, content)
        return content, total_folders, known_dirs
