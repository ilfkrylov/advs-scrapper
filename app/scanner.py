from __future__ import annotations

from datetime import UTC, datetime
from logging import Logger

from app.avito_page import read_listings
from app.models import Listing, ScannerConfig, TargetConfig, TargetState
from app.notifier import TelegramNotifier
from app.storage import JsonStateStore


def detect_new_top_items(current: list[Listing], seen: list[Listing]) -> list[Listing]:
    if not seen:
        return []

    seen_url_ids = {item.url_id for item in seen}
    new_items: list[Listing] = []
    for item in current:
        if item.url_id in seen_url_ids:
            break
        new_items.append(item)
    return new_items


def build_updated_state(current: list[Listing]) -> list[Listing]:
    return list(current)


def utc_now_iso() -> str:
    return datetime.now(UTC).isoformat()


def check_target(
    *,
    target: TargetConfig,
    scanner_config: ScannerConfig,
    page,
    state_store: JsonStateStore,
    state_map: dict[str, TargetState],
    notifier: TelegramNotifier,
    logger: Logger,
) -> tuple[list[Listing], list[Listing]] | None:
    logger.info("Checking target: %s", target.name)
    target_state = state_map.setdefault(target.name, TargetState())
    target_state.last_checked_at = utc_now_iso()
    current_items = read_listings(page=page, url=target.url, max_items_to_scan=scanner_config.max_items_to_scan, notifier=notifier)
    logger.info("Scanned %s items for target: %s", len(current_items), target.name)

    if not target_state.initialized or not target_state.seen_items:
        target_state.initialized = True
        target_state.seen_items = build_updated_state(current_items)
        target_state.last_success_at = utc_now_iso()
        state_store.save_typed(state_map)
        logger.info("Initialized baseline for target: %s", target.name)
        return None

    new_items = detect_new_top_items(current=current_items, seen=target_state.seen_items)
    if not new_items:
        target_state.seen_items = build_updated_state(current_items)
        target_state.last_success_at = utc_now_iso()
        state_store.save_typed(state_map)
        logger.info("No new items for target: %s", target.name)
        return None

    return new_items, current_items
