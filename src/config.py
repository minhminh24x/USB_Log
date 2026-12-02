"""Configuration loader and validator for USB Monitor v2.0."""

import json
import os
from typing import Any, Dict

DEFAULT_CONFIG: Dict[str, Any] = {
    "debounce_seconds": 1.5,
    "batch_threshold": 8,
    "heartbeat_seconds": 15.0,
    "track_clipboard_out": True,
    "track_veracrypt": True,
    "monitor_all_new_drives": False,
    "track_file_size": True,
    "forensic_sha256_on_out": False,
    "max_hash_size_mb": 50,
    "max_log_size_mb": 10,
    "generate_html_dashboard": True,
    "tree_max_depth": 12,
    "ignored_dirs": [
        ".system",
        ".usb_data",
        "usb_logs",
        "usb_log",
        "usb-log",
        "$recycle.bin",
        "system volume information",
        "__pycache__",
        ".git",
        "build",
        "dist",
    ],
    "ignored_extensions": [
        ".tmp",
        ".crdownload",
        ".part",
        ".download",
    ],
    "alerts": {
        "enabled": False,
        "notify_on_plug_in": True,
        "notify_on_veracrypt": True,
        "notify_on_mass_out_threshold": 20,
        "telegram_bot_token": "",
        "telegram_chat_id": "",
        "discord_webhook_url": "",
    },
}


def _deep_merge(base: Dict[str, Any], override: Dict[str, Any]) -> Dict[str, Any]:
    merged = {}
    for k, v in base.items():
        if isinstance(v, dict):
            merged[k] = _deep_merge(v, override.get(k, {}) if isinstance(override.get(k), dict) else {})
        elif isinstance(v, list):
            val = override.get(k)
            merged[k] = list(val) if isinstance(val, list) else list(v)
        else:
            merged[k] = override.get(k, v)
    return merged


def load_config(config_path: str, create_if_missing: bool = True) -> Dict[str, Any]:
    """Load config.json merged with safe defaults. Auto-creates default file if absent."""
    user_cfg: Dict[str, Any] = {}
    if config_path and os.path.exists(config_path):
        try:
            with open(config_path, "r", encoding="utf-8") as f:
                loaded = json.load(f)
                if isinstance(loaded, dict):
                    user_cfg = loaded
        except Exception:
            user_cfg = {}

    cfg = _deep_merge(DEFAULT_CONFIG, user_cfg)

    # Clamp numeric values to safe ranges
    cfg["debounce_seconds"] = max(0.2, min(float(cfg.get("debounce_seconds", 1.5)), 30.0))
    cfg["batch_threshold"] = max(2, min(int(cfg.get("batch_threshold", 8)), 500))
    cfg["heartbeat_seconds"] = max(5.0, min(float(cfg.get("heartbeat_seconds", 15.0)), 300.0))
    cfg["max_hash_size_mb"] = max(1, min(int(cfg.get("max_hash_size_mb", 50)), 500))
    cfg["max_log_size_mb"] = max(1, min(int(cfg.get("max_log_size_mb", 10)), 500))
    cfg["tree_max_depth"] = max(1, min(int(cfg.get("tree_max_depth", 12)), 64))

    # Normalize lists to lowercase
    cfg["ignored_dirs"] = [str(d).strip().lower() for d in cfg.get("ignored_dirs", []) if str(d).strip()]
    cfg["ignored_extensions"] = [
        (str(e).strip().lower() if str(e).strip().startswith(".") else "." + str(e).strip().lower())
        for e in cfg.get("ignored_extensions", [])
        if str(e).strip()
    ]

    if create_if_missing and config_path and not os.path.exists(config_path):
        try:
            os.makedirs(os.path.dirname(config_path), exist_ok=True)
            tmp_path = config_path + ".tmp"
            with open(tmp_path, "w", encoding="utf-8") as f:
                json.dump(cfg, f, ensure_ascii=False, indent=2)
            os.replace(tmp_path, config_path)
        except Exception:
            pass

    return cfg
