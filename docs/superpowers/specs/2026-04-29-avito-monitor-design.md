# Avito Monitor MVP Design

**Date:** 2026-04-29

## Goal

Build a simple but working Python application that periodically checks preconfigured Avito search URLs, detects newly appeared listings at the top of the results ordered by date, and sends one summary notification per check to Telegram via direct Bot API HTTP requests.

## Scope

This MVP targets one site, Avito, and one monitoring flow:

- Load search URLs from configuration.
- Use Playwright to imitate real browser behavior.
- Ensure sorting is set to `По дате` before reading listings.
- Read top listing cards from the search results page.
- Persist already seen listings across restarts.
- Skip notifications on first run for a new target.
- Notify only when new listings appear at the top of the results.
- Support configurable `headless` / `headful` mode.
- Support per-target polling interval.
- Apply one global jitter before each check, including the first one.
- Apply config changes only after process restart.

Out of scope for MVP:

- Multi-site support.
- Runtime config reload.
- Databases.
- Telegram SDKs or long-running bot service.
- Detection of listing edits or reordering beyond the top-prefix model.

## Architecture

The application runs as a single Python process with `asyncio`.

- One shared Playwright `browser` process for the whole application.
- One shared browser `context` for the whole application.
- One async worker task per configured target URL.
- One persistent Playwright `page` per target, created once at startup and reused on every cycle.
- One global `asyncio.Lock` to serialize actual site checks so tasks cannot drive the browser concurrently.

This gives a stable MVP model:

- timers remain independent per target;
- browser activity is serialized for safety;
- pages do not accumulate over time;
- a broken page can be recreated only for the affected target.

## Configuration

The application reads `config.yaml` on startup.

Example shape:

```yaml
browser:
  headless: true

scheduler:
  global_jitter_sec: 20

scanner:
  max_items_to_scan: 30

telegram:
  bot_token_env: TELEGRAM_BOT_TOKEN
  chat_id_env: TELEGRAM_CHAT_ID

targets:
  - name: avito_shvertbot
    url: "https://www.avito.ru/all/transport?context=..."
    interval_sec: 180
```

Rules:

- `targets[].interval_sec` is defined per target.
- `scheduler.global_jitter_sec` is shared by all targets.
- Before every check, including the first, each worker waits `random(0..global_jitter_sec)`.
- New or changed targets are applied only after restarting the application.

## State Persistence

State is stored in `data/state.json` and survives restarts.

For each target, the stored state contains:

- `initialized`
- `seen_items`
- `last_checked_at`
- `last_success_at`

Each item in `seen_items` contains:

- `title`
- `price`
- `location`
- `url`

The stored list represents the latest scanned top slice of results, limited by `scanner.max_items_to_scan`.

## Listing Identity And Comparison

For MVP, the unique comparison key is the listing title text from the card link.

The page script extracts from each listing card:

- `title`
- `price`
- `location`
- absolute listing URL derived from the relative `href`

Comparison algorithm:

1. Open the configured search URL.
2. Ensure sorting is set to `По дате`.
3. Read the top `max_items_to_scan` cards in displayed order.
4. If the target is not initialized or has no stored items:
   - store the current slice as baseline;
   - mark the target initialized;
   - do not send notifications.
5. Otherwise, walk the current slice from top to bottom and collect a contiguous prefix of items whose `title` is not present in stored items.
6. Stop at the first known `title`.
7. If the prefix is non-empty, treat it as the set of newly appeared top listings.
8. Removed old listings do not produce notifications.
9. After a successful notification send, replace stored items with the current scanned slice.

This model assumes Avito search results are sorted with newest items first.

## Browser Automation Behavior

The Avito Playwright scenario for MVP does the following:

1. Reuse the target's persistent `page`.
2. Navigate to the target URL.
3. Wait for the results area to render.
4. Check the sort control.
5. If the sort is not `По дате`, switch it to `По дате` and wait for the page to refresh.
6. Read listing cards from the page.
7. Return normalized listing objects to the scanner.

If a target page becomes invalid due to Playwright failure:

- log the failure;
- close only that page if possible;
- create a fresh page for that target;
- retry on the next scheduled cycle.

## Scheduling Model

Each target runs in its own async loop:

1. Wait random jitter before the first check.
2. Acquire the global browser-check lock.
3. Perform one check.
4. Release the lock.
5. Wait `interval_sec + random(0..global_jitter_sec)`.
6. Repeat until shutdown.

This means target timers are independent, but actual site access is serialized for stability.

## Telegram Notification Model

Notifications use direct HTTP requests to Telegram Bot API. No Telegram library or separate bot service is used.

When new items are found for a target, the app sends one summary message for that target and check.

Each item in the summary includes:

- title
- price
- location
- absolute URL

If no new items are found, no notification is sent.

## Failure Handling

The application should be allowed to fail locally per check, but it should not crash the whole process under normal recoverable errors.

Rules:

- Every worker loop uses `try/except` around one full cycle.
- Errors are logged with target context.
- Failure of one target must not stop other targets.
- State write failures are logged separately.
- If a check finds new items but Telegram notification fails, state for that target is not updated, so the notification opportunity is not lost.
- Unhandled exceptions at app boundaries should be minimized and logged.

## Logging

MVP logging should be simple and explicit:

- startup configuration summary without secrets;
- per-target wait and check start;
- sort normalization actions;
- number of cards scanned;
- number of new items found;
- Telegram send success or failure;
- page recreation events;
- state read/write failures.

## File Layout

Planned project structure:

```text
app/
  main.py
  config.py
  models.py
  storage.py
  scheduler.py
  scanner.py
  avito_page.py
  notifier.py
config.yaml.example
data/
  state.json
README.md
docs/
  superpowers/
    specs/
      2026-04-29-avito-monitor-design.md
    gaps/
      2026-04-29-avito-monitor-gap-register.md
```

Responsibilities:

- `main.py`: startup, shutdown, Playwright lifecycle.
- `config.py`: config loading and validation.
- `models.py`: typed data structures.
- `storage.py`: persistent JSON state read/write.
- `scheduler.py`: async worker loops and jitter timing.
- `scanner.py`: target check orchestration.
- `avito_page.py`: Avito-specific Playwright scenario.
- `notifier.py`: Telegram Bot API HTTP client.

## Testing Strategy

For MVP, focus on high-value tests around deterministic logic:

- config parsing and validation;
- state persistence;
- top-prefix comparison logic;
- first-run suppression behavior;
- state update only after successful notification;
- jitter range calculation;
- message formatting for Telegram.

Browser automation can be covered by a smaller number of integration-oriented tests or manual verification first, since the selector layer is site-specific and likely to change.

## Operational Behavior

- Operators edit `config.yaml` to add or modify targets.
- Changes take effect only after process restart.
- `data/state.json` must be kept between restarts.
- Missing Telegram environment variables should produce a clear startup error.

## Gap Register Reference

Known MVP gaps are tracked in:

- `docs/superpowers/gaps/2026-04-29-avito-monitor-gap-register.md`
