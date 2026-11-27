from __future__ import annotations

from pathlib import Path

import yaml

from app.models import (
    AppConfig,
    BrowserConfig,
    LoggingConfig,
    ScannerConfig,
    SchedulerConfig,
    TargetConfig,
    TelegramConfig,
)


def load_config(path: Path) -> AppConfig:
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("config root must be a mapping")

    targets = raw.get("targets", [])
    if not targets:
        raise ValueError("config must contain at least one target")

    scheduler = raw.get("scheduler", {})
    scanner = raw.get("scanner", {})
    logging = raw.get("logging", {})
    telegram = raw.get("telegram", {})

    return AppConfig(
        browser=BrowserConfig(
            headless=bool(raw.get("browser", {}).get("headless", False)),
            offscreen=bool(raw.get("browser", {}).get("offscreen", True)),
        ),
        scheduler=SchedulerConfig(
            interval_sec=int(scheduler["interval_sec"]),
            global_jitter_sec=int(scheduler["global_jitter_sec"]),
        ),
        scanner=ScannerConfig(
            max_items_to_scan=int(scanner["max_items_to_scan"]),
            retry_on_error=bool(scanner.get("retry_on_error", False)),
        ),
        logging=LoggingConfig(file=str(logging.get("file", "logs/avito-monitor.log"))),
        telegram=TelegramConfig(
            bot_token_env=str(telegram["bot_token_env"]),
            chat_id_env=str(telegram["chat_id_env"]),
            topic_id_env=str(telegram.get("topic_id_env", "") or ""),
        ),
        targets=[
            TargetConfig(
                name=str(item["name"]),
                url=str(item["url"]),
            )
            for item in targets
        ],
    )
