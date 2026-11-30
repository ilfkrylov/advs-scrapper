from __future__ import annotations

import argparse
import logging
import os
from pathlib import Path

from playwright.sync_api import sync_playwright

from app.config import load_config
from app.notifier import TelegramNotifier
from app.scheduler import build_browser_args, run_scheduler
from app.storage import JsonStateStore

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config.yaml"
DEFAULT_STATE_PATH = PROJECT_ROOT / "data" / "state.json"


def resolve_config_value(value: str) -> str:
    stripped_value = value.strip()
    if not stripped_value:
        return ""
    return os.getenv(stripped_value, stripped_value)


def resolve_project_path(path_value: str | None, fallback: Path) -> Path:
    if not path_value:
        return fallback
    candidate = Path(path_value)
    if candidate.is_absolute():
        return candidate
    return PROJECT_ROOT / candidate


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Monitor Avito search URLs and notify via Telegram.")
    parser.add_argument("--config", default=None, help="Path to config yaml file.")
    parser.add_argument("--state", default=None, help="Path to persistent state file.")
    parser.add_argument("--log-level", default="INFO", help="Python logging level.")
    return parser


def configure_logging(log_level: str, log_file: Path) -> logging.Logger:
    log_file.parent.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("avito-monitor")
    logger.setLevel(getattr(logging, log_level.upper(), logging.INFO))
    logger.handlers.clear()
    logger.propagate = False

    formatter = logging.Formatter("%(asctime)s %(levelname)s %(name)s %(message)s")

    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setFormatter(formatter)
    logger.addHandler(file_handler)

    console_handler = logging.StreamHandler()
    console_handler.setFormatter(formatter)
    logger.addHandler(console_handler)

    return logger


def run(config_path: Path, state_path: Path, log_level: str) -> int:
    config = load_config(config_path)
    log_file = resolve_project_path(config.logging.file, PROJECT_ROOT / "logs" / "avito-monitor.log")
    logger = configure_logging(log_level, log_file)
    try:
        bot_token = resolve_config_value(config.telegram.bot_token_env)
        chat_id = resolve_config_value(config.telegram.chat_id_env)
        topic_id = resolve_config_value(config.telegram.topic_id_env)
        if not bot_token or not chat_id:
            raise RuntimeError(
                "telegram credentials are missing; set configured bot token and chat id environment variables"
            )

        state_store = JsonStateStore(state_path)
        notifier = TelegramNotifier(bot_token=bot_token, chat_id=chat_id, topic_id=topic_id)

        logger.info("Application started. Project root: %s", PROJECT_ROOT)
        logger.info("Using config path: %s", config_path)
        logger.info("Using state path: %s", state_path)
        logger.info("Using log file: %s", log_file)
        logger.info(
            "Starting with %s targets, headless=%s, offscreen=%s",
            len(config.targets),
            config.browser.headless,
            config.browser.offscreen,
        )

        browser_args = build_browser_args(
            headless=config.browser.headless,
            offscreen=config.browser.offscreen,
        )

        with sync_playwright() as playwright:
            browser = playwright.chromium.launch(
                headless=config.browser.headless,
                args=browser_args,
            )
            try:
                run_scheduler(
                    config=config,
                    config_path=config_path,
                    state_store=state_store,
                    browser=browser,
                    notifier=notifier,
                    logger=logger,
                    playwright=playwright,
                )
            finally:
                browser.close()
        return 0
    except Exception:
        logger.exception("Application terminated with an unrecoverable error")
        raise


def main() -> int:
    args = build_parser().parse_args()
    config_path = resolve_project_path(args.config, DEFAULT_CONFIG_PATH)
    state_path = resolve_project_path(args.state, DEFAULT_STATE_PATH)
    return run(
        config_path=config_path,
        state_path=state_path,
        log_level=args.log_level,
    )


if __name__ == "__main__":
    raise SystemExit(main())
