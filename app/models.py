from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class Listing:
    title: str
    price: str
    location: str
    url: str
    url_id: str = ""

    def __post_init__(self) -> None:
        self.url = self.url.strip()
        self.url_id = self.build_url_id(self.url)

    @staticmethod
    def build_url_id(url: str) -> str:
        return url.partition("?")[0].strip()

    def to_dict(self) -> dict[str, str]:
        return {
            "title": self.title,
            "price": self.price,
            "location": self.location,
            "url": self.url,
            "url_id": self.url_id,
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "Listing":
        return cls(
            title=str(payload.get("title", "")).strip(),
            price=str(payload.get("price", "")).strip(),
            location=str(payload.get("location", "")).strip(),
            url=str(payload.get("url", "")).strip(),
        )


@dataclass(slots=True)
class BrowserConfig:
    headless: bool
    offscreen: bool = True


@dataclass(slots=True)
class SchedulerConfig:
    interval_sec: int
    global_jitter_sec: int


@dataclass(slots=True)
class ScannerConfig:
    max_items_to_scan: int
    retry_on_error: bool = False


@dataclass(slots=True)
class LoggingConfig:
    file: str


@dataclass(slots=True)
class TelegramConfig:
    bot_token_env: str
    chat_id_env: str
    topic_id_env: str = ""


@dataclass(slots=True)
class TargetConfig:
    name: str
    url: str


@dataclass(slots=True)
class AppConfig:
    browser: BrowserConfig
    scheduler: SchedulerConfig
    scanner: ScannerConfig
    logging: LoggingConfig
    telegram: TelegramConfig
    targets: list[TargetConfig]


@dataclass(slots=True)
class TargetState:
    initialized: bool = False
    seen_items: list[Listing] = field(default_factory=list)
    last_checked_at: str | None = None
    last_success_at: str | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "initialized": self.initialized,
            "seen_items": [item.to_dict() for item in self.seen_items],
            "last_checked_at": self.last_checked_at,
            "last_success_at": self.last_success_at,
        }

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> "TargetState":
        return cls(
            initialized=bool(payload.get("initialized", False)),
            seen_items=[Listing.from_dict(item) for item in payload.get("seen_items", [])],
            last_checked_at=payload.get("last_checked_at"),
            last_success_at=payload.get("last_success_at"),
        )
