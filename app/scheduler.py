from __future__ import annotations

import contextlib
import random
import time
from collections import OrderedDict
from logging import Logger
from pathlib import Path

from app.config import load_config
from app.models import AppConfig, Listing, ScannerConfig, TargetConfig, TargetState
from app.notifier import TelegramNotifier
from app.scanner import build_updated_state, check_target, utc_now_iso
from app.storage import JsonStateStore

DEFAULT_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/135.0.0.0 Safari/537.36"
)


def build_browser_args(*, headless: bool, offscreen: bool) -> list[str]:
    browser_args = [
        "--disable-blink-features=AutomationControlled",
        "--deny-permission-prompts",
    ]
    if not headless and offscreen:
        browser_args.append("--window-position=-2000,-2000")
    return browser_args


def create_context_and_page(browser):
    context = browser.new_context(
        locale="ru-RU",
        timezone_id="Europe/Moscow",
        user_agent=DEFAULT_USER_AGENT,
        viewport={"width": 1440, "height": 900},
    )
    page = context.new_page()
    return context, page


def _check_target_in_browser(
    *,
    browser,
    target: TargetConfig,
    scanner_config: ScannerConfig,
    state_store: JsonStateStore,
    state_map: dict[str, TargetState],
    notifier: TelegramNotifier,
    logger: Logger,
) -> tuple[list[Listing], list[Listing]] | None:
    context = None
    page = None
    try:
        context, page = create_context_and_page(browser)
        return check_target(
            target=target,
            scanner_config=scanner_config,
            page=page,
            state_store=state_store,
            state_map=state_map,
            notifier=notifier,
            logger=logger,
        )
    finally:
        if page is not None:
            with contextlib.suppress(Exception):
                page.close()
        if context is not None:
            with contextlib.suppress(Exception):
                context.close()


def run_scheduler(
    *,
    config: AppConfig,
    config_path: Path | None = None,
    state_store: JsonStateStore,
    browser,
    notifier: TelegramNotifier,
    logger: Logger,
    playwright=None,
) -> None:
    state_map = state_store.load_typed()

    while True:
        if config_path is not None:
            try:
                config = load_config(config_path)
                logger.info("Configuration reloaded from %s", config_path)
            except Exception:
                logger.exception(
                    "Failed to reload configuration from %s; using the last valid configuration",
                    config_path,
                )

        logger.info("Starting full iteration for %s targets", len(config.targets))
        pending: list[tuple[TargetConfig, list[Listing], list[Listing]]] = []
        for index, target in enumerate(config.targets):
            try:
                result = _check_target_in_browser(
                    browser=browser,
                    target=target,
                    scanner_config=config.scanner,
                    state_store=state_store,
                    state_map=state_map,
                    notifier=notifier,
                    logger=logger,
                )
                if result is not None:
                    new_items, current_items = result
                    pending.append((target, new_items, current_items))
            except Exception as exc:
                should_retry = (
                    config.scanner.retry_on_error
                    and config.browser.offscreen
                    and playwright is not None
                )
                if not should_retry:
                    logger.exception("Target check failed: %s", target.name)
                    with contextlib.suppress(Exception):
                        notifier.send_error(target_name=target.name, error=exc)
                else:
                    logger.exception(
                        "Target check failed: %s; retrying once with offscreen=False",
                        target.name,
                    )
                    retry_browser = None
                    try:
                        retry_browser = playwright.chromium.launch(
                            headless=config.browser.headless,
                            args=build_browser_args(
                                headless=config.browser.headless,
                                offscreen=False,
                            ),
                        )
                        result = _check_target_in_browser(
                            browser=retry_browser,
                            target=target,
                            scanner_config=config.scanner,
                            state_store=state_store,
                            state_map=state_map,
                            notifier=notifier,
                            logger=logger,
                        )
                        if result is not None:
                            new_items, current_items = result
                            pending.append((target, new_items, current_items))
                    except Exception as retry_exc:
                        logger.exception("Target retry failed: %s", target.name)
                        with contextlib.suppress(Exception):
                            notifier.send_error(target_name=target.name, error=retry_exc)
                    finally:
                        if retry_browser is not None:
                            with contextlib.suppress(Exception):
                                retry_browser.close()

            if index < len(config.targets) - 1:
                inter_target_delay = random.randint(1, max(1, config.scheduler.global_jitter_sec))
                logger.info("Waiting %s seconds before next target", inter_target_delay)
                time.sleep(inter_target_delay)

        # Keep the first occurrence of each url_id and retain its original target.
        grouped: OrderedDict[str, tuple[TargetConfig, list[Listing], list[Listing]]] = OrderedDict()
        seen_url_ids: set[str] = set()
        for target, items, current_items in pending:
            accepted = [item for item in items if item.url_id not in seen_url_ids]
            seen_url_ids.update(item.url_id for item in items)
            if accepted:
                if target.name not in grouped:
                    grouped[target.name] = (target, [], current_items)
                grouped[target.name][1].extend(accepted)

        notified_target_names = set(grouped)
        for target, _, current_items in pending:
            if target.name in notified_target_names:
                continue
            target_state = state_map[target.name]
            target_state.seen_items = build_updated_state(current_items)
            target_state.last_success_at = utc_now_iso()
            state_store.save_typed(state_map)
            logger.info("No unique new items for target: %s", target.name)

        for target, items, current_items in grouped.values():
            try:
                notifier.send_summary(target_name=target.name, listings=items)
            except Exception as exc:
                logger.exception("Target notification failed: %s", target.name)
                with contextlib.suppress(Exception):
                    notifier.send_error(target_name=target.name, error=exc)
                continue

            target_state = state_map[target.name]
            target_state.seen_items = build_updated_state(current_items)
            target_state.last_success_at = utc_now_iso()
            state_store.save_typed(state_map)
            logger.info("Sent notification for target: %s with %s new items", target.name, len(items))

        logger.info("Iteration completed. Waiting %s seconds before next iteration", config.scheduler.interval_sec)
        time.sleep(config.scheduler.interval_sec)
