from __future__ import annotations

import random
import time
from urllib.parse import urljoin

from playwright.sync_api import Locator, Page, expect

from app.models import Listing
from app.notifier import TelegramNotifier

SORT_BUTTON_LABEL = "По дате"
SORT_TITLE_MARKER = "sort/title"
ITEM_MARKER = "item"
ITEM_ADDRESS_MARKER = "item-location"


def human_pause(min_seconds: float = 1.0, max_seconds: float = 4.0) -> None:
    time.sleep(random.uniform(min_seconds, max_seconds))


def ensure_not_blocked(page: Page, notifier: TelegramNotifier) -> None:
    body_text = (page.locator("body").text_content() or "").lower()
    blocked_markers = (
        "доступ ограничен",
        "подозрительная активность",
        "подтвердите, что вы не робот",
    )
    if any(marker in body_text for marker in blocked_markers):
        notifier.send_captcha()
        time.sleep(180)
        body_text = (page.locator("body").text_content() or "").lower()
        if any(marker in body_text for marker in blocked_markers):
            raise RuntimeError("avito blocked this session or requested anti-bot verification")


def get_sort_control(page: Page) -> Locator:
    sort_title = page.locator(f"span[data-marker='{SORT_TITLE_MARKER}']").first
    sort_title.wait_for(state="visible")
    sort_button = sort_title.locator("xpath=ancestor::button[1]").first
    if sort_button.count():
        return sort_button
    return sort_title


def ensure_sort_by_date(page: Page, notifier: TelegramNotifier) -> None:
    human_pause()
    sort_control = get_sort_control(page)
    current_text = (sort_control.text_content() or "").replace("\xa0", " ").strip()
    if SORT_BUTTON_LABEL in current_text:
        return

    human_pause()
    sort_control.click()
    human_pause()

    option = page.locator(f"text='{SORT_BUTTON_LABEL}'").first
    if not option.count():
        raise RuntimeError("could not find Avito sort option 'По дате'")

    option.click()
    try:
        expect(page.locator(f"span[data-marker='{SORT_TITLE_MARKER}']").first).to_contain_text(
            SORT_BUTTON_LABEL, timeout=30000
        )
        page.locator(f"div[data-marker='{ITEM_MARKER}']").first.wait_for(
            state="visible", timeout=30000
        )
    except Exception as exc:
        ensure_not_blocked(page, notifier)
        raise RuntimeError(
            f"Failed to wait for results after selecting sort '{SORT_BUTTON_LABEL}'; "
            f"expected selected sort and visible listing cards; url={page.url}: {exc}"
        ) from exc
    human_pause()
    ensure_not_blocked(page, notifier)


def _card_element(card: Locator, selector: str, field: str) -> Locator:
    element = card.locator(selector)
    count = element.count()
    if count != 1:
        raise ValueError(f"Card field {field}: expected 1 element, found {count}; selector={selector}")
    return element


def parse_card(card: Locator) -> Listing:
    realty_price = card.locator("span[class^='inlineNormalizedPrice-']")
    if realty_price.count():
        link = _card_element(card, "h2 a[itemprop='url'], h5 a[itemprop='url']", "title/link")
        title = (link.text_content() or "").strip()
        href = link.get_attribute("href") or ""
        total = _card_element(card, "span[data-marker='item-price-value']", "total price")
        per_meter = _card_element(card, "span[class^='inlineNormalizedPrice-']", "price per square metre")
        price = f"{(total.text_content() or '').strip()} / {(per_meter.text_content() or '').strip()}"
        address = _card_element(card, f"div[data-marker='{ITEM_ADDRESS_MARKER}']", "location")
        parts = []
        for marker in ("street_link", "house_link"):
            part = address.locator(f"a[data-marker='{marker}']")
            if part.count():
                parts.append((_card_element(address, f"a[data-marker='{marker}']", marker).text_content() or "").strip())
        location = ", ".join(part for part in parts if part)
    else:
        link = _card_element(card, "h2 a[itemprop='url'], h5 a[itemprop='url']", "title/link")
        title = (link.get_attribute("title") or link.text_content() or "").strip()
        href = link.get_attribute("href") or ""
        price = (_card_element(card, "[itemprop='price']", "price").get_attribute("content") or "").strip()
        location = (_card_element(card, f"div[data-marker='{ITEM_ADDRESS_MARKER}']", "location").text_content() or "").strip()

    if not title or not href:
        raise ValueError("Card title or link href is empty")
    return Listing(title=title, price=price, location=location, url=urljoin("https://www.avito.ru", href))


def read_listings(page: Page, url: str, max_items_to_scan: int, notifier: TelegramNotifier) -> list[Listing]:
    human_pause()
    page.goto(url, wait_until="domcontentloaded")
    human_pause()
    ensure_not_blocked(page, notifier)
    ensure_sort_by_date(page, notifier)
    human_pause()

    cards = page.locator(f"div[data-marker='{ITEM_MARKER}']")
    count = min(cards.count(), max_items_to_scan)
    listings: list[Listing] = []

    for index in range(count):
        card = cards.nth(index)
        item_id = card.get_attribute("data-item-id") or card.get_attribute("id") or "unknown"
        try:
            listings.append(parse_card(card))
        except Exception as exc:
            raise RuntimeError(
                f"Cannot parse card #{index + 1}, item_id={item_id}, search={url}: {exc}"
            ) from exc

    return listings
