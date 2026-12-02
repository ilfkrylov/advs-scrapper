from __future__ import annotations

import json
from html import escape
import urllib.error
import urllib.request

from app.models import Listing


def format_summary_message(target_name: str, listings: list[Listing]) -> str:
    lines = [f"<b>{escape(target_name)}</b>"]
    for index, item in enumerate(listings, start=1):
        lines.extend(["", f'{index}. <a href="{escape(item.url, quote=True)}">{escape(item.title)}</a>', f"Price: {escape(item.price)}"])
        if item.location.strip():
            lines.append(f"Location: {escape(item.location)}")
    return "\n".join(lines)


class TelegramNotifier:
    def __init__(self, bot_token: str, chat_id: str, topic_id: str = "") -> None:
        self._bot_token = bot_token
        self._chat_id = chat_id
        self._topic_id = topic_id.strip()

    def send_summary(self, target_name: str, listings: list[Listing]) -> None:
        message = format_summary_message(target_name=target_name, listings=listings)
        self._post_message(message)

    def send_captcha(self) -> None:
        self._post_message("advs-scrapper: captcha error")

    def send_error(self, target_name: str, error: Exception) -> None:
        self._post_message(
            "\n".join(
                [
                    "advs-scrapper: target check failed",
                    f"Target: {escape(target_name)}",
                    f"Error: {escape(type(error).__name__ + ': ' + str(error))}",
                ]
            )
        )

    def _post_message(self, message: str) -> None:
        payload = json.dumps(self.build_payload(message)).encode("utf-8")
        request = urllib.request.Request(
            url=f"https://api.telegram.org/bot{self._bot_token}/sendMessage",
            data=payload,
            headers={"Content-Type": "application/json; charset=utf-8"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                if response.status >= 400:
                    raise RuntimeError(f"telegram api returned status {response.status}")
        except urllib.error.URLError as exc:
            raise RuntimeError(f"telegram api request failed: {exc}") from exc

    def build_payload(self, message: str) -> dict[str, object]:
        payload: dict[str, object] = {
            "chat_id": self._chat_id,
            "text": message,
            "parse_mode": "HTML",
            "disable_web_page_preview": True,
        }
        if self._topic_id:
            payload["message_thread_id"] = self._topic_id
        return payload
