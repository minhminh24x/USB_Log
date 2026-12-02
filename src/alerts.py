"""Optional asynchronous webhook alerts (Telegram Bot / Discord Webhook) using pure stdlib."""

import json
import threading
import urllib.request
from typing import Any, Dict


class AlertDispatcher:
    """Dispatches non-blocking notifications when explicitly enabled in `config.json`."""

    def __init__(self, alerts_cfg: Dict[str, Any]):
        self.cfg = alerts_cfg or {}
        self.enabled = bool(self.cfg.get("enabled", False))
        self.tg_token = str(self.cfg.get("telegram_bot_token", "")).strip()
        self.tg_chat = str(self.cfg.get("telegram_chat_id", "")).strip()
        self.discord_url = str(self.cfg.get("discord_webhook_url", "")).strip()

    def is_configured(self) -> bool:
        return self.enabled and (bool(self.tg_token and self.tg_chat) or bool(self.discord_url))

    def send_async(self, title: str, message: str) -> None:
        if not self.is_configured():
            return
        t = threading.Thread(
            target=self._send_sync,
            args=(title, message),
            daemon=True,
            name="AlertDispatcher",
        )
        t.start()

    def _send_sync(self, title: str, message: str) -> None:
        full_text = f"[USB Monitor] {title}\n{message}"

        if self.tg_token and self.tg_chat:
            try:
                url = f"https://api.telegram.org/bot{self.tg_token}/sendMessage"
                payload = json.dumps({"chat_id": self.tg_chat, "text": full_text}).encode("utf-8")
                req = urllib.request.Request(
                    url,
                    data=payload,
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=5):
                    pass
            except Exception:
                pass

        if self.discord_url:
            try:
                payload = json.dumps({"content": f"**{title}**\n{message}"}).encode("utf-8")
                req = urllib.request.Request(
                    self.discord_url,
                    data=payload,
                    headers={
                        "Content-Type": "application/json",
                        "User-Agent": "USB-Monitor/2.0",
                    },
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=5):
                    pass
            except Exception:
                pass
