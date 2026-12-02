"""Comprehensive unit and Windows ReadDirectoryChangesW integration tests for USB Monitor v2.0."""

import json
import os
import shutil
import tempfile
import threading
import time
import unittest

from src.config import load_config
from src.dashboard import generate_dashboard
from src.engine import USBMonitorEngine
from src.storage import AtomicStateStore, MultiFormatLogger, compute_sha256, format_size
from src import win32_api as w32


class TestConfigAndStorage(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="usblog_test_cfg_")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_config_defaults_and_clamping(self):
        cfg_path = os.path.join(self.tmp, "config.json")
        cfg = load_config(cfg_path, create_if_missing=True)
        self.assertTrue(os.path.exists(cfg_path))
        self.assertEqual(cfg["batch_threshold"], 8)
        self.assertAlmostEqual(cfg["debounce_seconds"], 1.5)

        # Out-of-bounds values get clamped safely
        with open(cfg_path, "w", encoding="utf-8") as f:
            json.dump({"debounce_seconds": -5, "batch_threshold": 9999, "ignored_extensions": ["TMP"]}, f)
        cfg2 = load_config(cfg_path, create_if_missing=False)
        self.assertAlmostEqual(cfg2["debounce_seconds"], 0.2)
        self.assertEqual(cfg2["batch_threshold"], 500)
        self.assertIn(".tmp", cfg2["ignored_extensions"])

    def test_atomic_state_store_backup_recovery(self):
        st_path = os.path.join(self.tmp, "state.json")
        store = AtomicStateStore(st_path)
        store.save({"device_name": "TEST_USB", "total_plug_count": 3, "sessions": [{"session_id": 1}]})
        store.save({"device_name": "TEST_USB", "total_plug_count": 4, "sessions": [{"session_id": 1}, {"session_id": 2}]})

        # Corrupt primary file simulating sudden USB unplug mid-write
        with open(st_path, "w", encoding="utf-8") as f:
            f.write("{corrupted json...")

        recovered = store.load()
        self.assertEqual(recovered["total_plug_count"], 3)
        self.assertEqual(len(recovered["sessions"]), 1)

    def test_multiformat_logger_markdown_and_rotation(self):
        logs_dir = os.path.join(self.tmp, "logs")
        logger = MultiFormatLogger(logs_dir, max_log_size_mb=1, printer=None)
        logger.write_session_banner(
            "SESSION #1 — PLUG-IN",
            ["SESSION #1 | PLUG-IN: 2026/12/02 10:00:00"],
            record={"time": "2026/12/02 10:00:00", "session_id": 1, "action": "Session", "summary": "Start"},
        )
        logger.write_event(
            "2026/12/02 10:00:05 In Docs/report.pdf [1.50 KB]",
            {
                "time": "2026/12/02 10:00:05",
                "session_id": 1,
                "action": "In",
                "tag": "",
                "target": "Docs/report.pdf",
                "size_bytes": 1536,
                "size_human": "1.50 KB",
            },
        )
        with open(logger.md_file, "r", encoding="utf-8") as f:
            md = f.read()
        self.assertIn("### SESSION #1 — PLUG-IN", md)
        self.assertIn("- `2026/12/02 10:00:05` `In` `Docs/report.pdf` *(1.50 KB)*", md)
        self.assertNotIn("`====", md)

        recent = logger.read_recent_events()
        self.assertEqual(len(recent), 2)
        self.assertEqual(recent[1]["target"], "Docs/report.pdf")

    def test_sha256_and_format_size(self):
        p = os.path.join(self.tmp, "sample.bin")
        with open(p, "wb") as f:
            f.write(b"hello usb monitor")
        digest = compute_sha256(p)
        self.assertIsNotNone(digest)
        self.assertEqual(len(digest), 64)
        self.assertEqual(format_size(512), "512 B")
        self.assertEqual(format_size(2048), "2.00 KB")


class TestEngineLogic(unittest.TestCase):
    def setUp(self):
        # Intentionally include "usb_log" in parent temp path to verify component-based ignore filter!
        self.tmp = tempfile.mkdtemp(prefix="dev_usb_log_test_")
        os.makedirs(os.path.join(self.tmp, "USB_Log"), exist_ok=True)
        os.makedirs(os.path.join(self.tmp, "Docs"), exist_ok=True)
        os.makedirs(os.path.join(self.tmp, "Media"), exist_ok=True)
        self.engine = USBMonitorEngine(
            target_drive=self.tmp,
            enable_mutex=False,
            enable_system_window=False,
            start_session=True,
            printer=lambda _: None,
        )

    def tearDown(self):
        self.engine.close_session(reason="TEST_DONE")
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_component_ignore_filter_allows_similar_names(self):
        # Parent path contains "usb_log", and filename contains "usb_log" -> MUST NOT be ignored!
        user_file = os.path.join(self.tmp, "Docs", "my_usb_log_notes.txt")
        self.assertFalse(self.engine._should_ignore_path(user_file, self.tmp))

        # System folder USB_Log/ -> MUST be ignored!
        sys_file = os.path.join(self.tmp, "USB_Log", "USB_Logs", "log_history.txt")
        self.assertTrue(self.engine._should_ignore_path(sys_file, self.tmp))

        # Ignored temp extension -> MUST be ignored!
        tmp_file = os.path.join(self.tmp, "Docs", "download.crdownload")
        self.assertTrue(self.engine._should_ignore_path(tmp_file, self.tmp))

    def test_smart_move_pairing_usb_and_veracrypt(self):
        # Regular USB Move (Delete + In with same basename)
        src_f = os.path.join(self.tmp, "Docs", "song.mp3")
        dst_f = os.path.join(self.tmp, "Media", "song.mp3")
        with open(dst_f, "wb") as f:
            f.write(b"1234567890")

        self.engine.log_entry("Delete", src_f, watch_root=self.tmp, is_dir=False)
        self.engine.log_entry("In", dst_f, watch_root=self.tmp, is_dir=False)
        self.engine.log_entry("Modify", dst_f, watch_root=self.tmp, is_dir=False)  # Should be deduplicated

        # VeraCrypt prefixed Move (was broken in v1.2!)
        vc_root = "Z:\\"
        self.engine.log_entry("Delete", "Z:\\Old\\secret.docx", tag="[VeraCrypt-Z:]", watch_root=vc_root, is_dir=False)
        self.engine.log_entry("In", "Z:\\Vault\\secret.docx", tag="[VeraCrypt-Z:]", watch_root=vc_root, is_dir=False)
        self.engine.log_entry("Modify", "Z:\\Vault\\secret.docx", tag="[VeraCrypt-Z:]", watch_root=vc_root, is_dir=False)

        self.engine._flush_buffer_now()

        with open(self.engine.txt_log_file, "r", encoding="utf-8") as f:
            txt = f.read()

        self.assertIn("Move Docs/song.mp3 to Media/ [10 B]", txt)
        self.assertIn("[VeraCrypt-Z:] Move Old/secret.docx to Vault/", txt)
        self.assertNotIn("Modify Docs/song.mp3", txt)
        self.assertNotIn("Modify Vault/secret.docx", txt)

    def test_folder_delete_updates_root_tree(self):
        new_folder = os.path.join(self.tmp, "TempFolder")
        os.makedirs(new_folder, exist_ok=True)
        self.engine.generate_folder_tree()
        with open(self.engine.root_tree_file, "r", encoding="utf-8") as f:
            self.assertIn("TempFolder/", f.read())

        os.rmdir(new_folder)
        self.engine.log_entry("Delete", new_folder, watch_root=self.tmp)
        self.engine._flush_buffer_now()

        with open(self.engine.txt_log_file, "r", encoding="utf-8") as f:
            self.assertIn("Delete TempFolder/", f.read())
        with open(self.engine.root_tree_file, "r", encoding="utf-8") as f:
            self.assertNotIn("TempFolder/", f.read())

    def test_batch_grouping_above_threshold(self):
        for i in range(12):
            p = os.path.join(self.tmp, "Media", f"pic_{i}.jpg")
            with open(p, "wb") as f:
                f.write(b"x" * 100)
            self.engine.log_entry("In", p, watch_root=self.tmp, is_dir=False)

        self.engine._flush_buffer_now()
        with open(self.engine.txt_log_file, "r", encoding="utf-8") as f:
            txt = f.read()
        self.assertIn("In Media/ and 12 items (.jpg) [1.17 KB]", txt)
        self.assertEqual(self.engine._session_stats["files_in"], 12)
        self.assertEqual(self.engine._session_stats["bytes_in"], 1200)

    def test_session_recovery_after_abrupt_unplug(self):
        # Leave current session active in state.json without calling close_session()
        self.engine._update_heartbeat(mark_completed=False)
        # Start a second engine instance simulating next plug-in
        engine2 = USBMonitorEngine(
            target_drive=self.tmp,
            enable_mutex=False,
            enable_system_window=False,
            start_session=True,
            printer=lambda _: None,
        )
        try:
            st = engine2.state_store.load()
            self.assertEqual(st["total_plug_count"], 2)
            self.assertEqual(st["sessions"][0]["status"], "Completed")
            self.assertEqual(st["sessions"][0]["close_reason"], "ABRUPT_UNPLUG")
            self.assertEqual(st["sessions"][1]["status"], "Active")
        finally:
            engine2.close_session(reason="TEST_DONE")

    def test_cut_to_pc_vs_internal_move_correlation(self):
        # 1. Cut + Internal Move -> should log Move, NOT Out
        p_src = os.path.join(self.tmp, "Docs", "internal.txt")
        p_dst = os.path.join(self.tmp, "Media", "internal.txt")
        with open(p_dst, "wb") as f:
            f.write(b"abc")
        with self.engine._cut_lock:
            self.engine._recent_cut_paths[self.engine._norm(p_src)] = time.monotonic() + 60.0
        self.engine.log_entry("Delete", p_src, watch_root=self.tmp, is_dir=False)
        self.engine.log_entry("In", p_dst, watch_root=self.tmp, is_dir=False)

        # 2. Cut + Delete (pasted onto PC) -> should log Delete AND Out
        p_out = os.path.join(self.tmp, "Docs", "moved_out.pdf")
        with self.engine._cut_lock:
            self.engine._recent_cut_paths[self.engine._norm(p_out)] = time.monotonic() + 60.0
        self.engine.log_entry("Delete", p_out, watch_root=self.tmp, is_dir=False)

        self.engine._flush_buffer_now()
        with open(self.engine.txt_log_file, "r", encoding="utf-8") as f:
            txt = f.read()

        self.assertIn("Move Docs/internal.txt to Media/", txt)
        self.assertNotIn("Out Docs/internal.txt", txt)
        self.assertIn("Out Docs/moved_out.pdf", txt)

    def test_system_event_window_starts_and_stops_cleanly(self):
        win = w32.SystemEventWindow(
            drive_letter="Z",
            on_safe_eject=lambda _: None,
            on_shutdown=lambda: None,
        )
        win.start(watch_path=None)
        self.assertIsNotNone(win._hwnd)
        win.stop()
        if win._thread:
            win._thread.join(timeout=2.0)
            self.assertFalse(win._thread.is_alive())

    def test_dashboard_html_generation_and_xss_safety(self):
        out_html = os.path.join(self.tmp, "dashboard_test.html")
        ok = generate_dashboard(
            out_html,
            state={"device_name": "TEST", "total_plug_count": 1, "sessions": []},
            events=[{"time": "2026/12/02 10:00:00", "session_id": 1, "action": "In", "target": "</script><img src=x>"}],
            folder_tree_text="E:/\n└── Docs/\n",
        )
        self.assertTrue(ok)
        with open(out_html, "r", encoding="utf-8") as f:
            html = f.read()
        self.assertNotIn("</script><img src=x>", html)
        self.assertIn("<\\/script><img src=x>", html)


class TestLiveDirectoryWatcherIntegration(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="usblog_live_")
        os.makedirs(os.path.join(self.tmp, "USB_Log"), exist_ok=True)
        self.engine = USBMonitorEngine(
            target_drive=self.tmp,
            enable_mutex=True,
            enable_system_window=False,
            start_session=True,
            printer=lambda _: None,
        )
        self.engine.DEBOUNCE_INTERVAL = 0.3

    def tearDown(self):
        self.engine.close_session(reason="INTEGRATION_DONE")
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_live_watch_and_graceful_stop_signal(self):
        t = threading.Thread(target=self.engine.run, daemon=True)
        t.start()
        time.sleep(0.4)

        # Perform real filesystem operations
        sub = os.path.join(self.tmp, "ProjectA")
        os.makedirs(sub)
        f1 = os.path.join(sub, "hello.txt")
        with open(f1, "w", encoding="utf-8") as f:
            f.write("Hello World!")
        f2 = os.path.join(sub, "renamed.txt")
        time.sleep(0.15)
        os.rename(f1, f2)
        time.sleep(0.8)

        # Trigger graceful IPC stop signal (`--stop`)
        self.assertTrue(w32.signal_stop_event(self.engine.instance_key))
        t.join(timeout=4.0)
        self.assertFalse(t.is_alive())

        with open(self.engine.txt_log_file, "r", encoding="utf-8") as f:
            txt = f.read()
        self.assertIn("Add ProjectA/", txt)
        self.assertIn("Move ProjectA/hello.txt to ProjectA/renamed.txt", txt)
        self.assertIn("STOP_SIGNAL", txt)
        self.assertTrue(os.path.exists(self.engine.dashboard_file))


if __name__ == "__main__":
    unittest.main(verbosity=2)
