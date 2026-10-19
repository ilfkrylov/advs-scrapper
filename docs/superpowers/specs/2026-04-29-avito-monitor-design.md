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
- Support a global iteration interval for the whole run.
- Support a global random delay between targets inside one iteration.
- Support Telegram chat and optional topic delivery.
- Apply config changes only after process restart.
- Write runtime logs to a file.

Out of scope for MVP:

- Multi-site support.
- Runtime config reload.
- Databases.
- Telegram SDKs or long-running bot service.
- Detection of listing edits or reordering beyond the top-prefix model.

## Terminology

- `project root` — the directory that contains `config.yaml`, `app/`, `data/`, `logs/`, and the rest of the project files.
- `launch directory` — the directory from which the IDE or Python process starts the application.

All default paths and all relative paths must resolve from the `project root`, not from the `launch directory`.

## Architecture

The application runs as a single Python process in a sequential, synchronous model.

- One shared Playwright `browser` process for the whole application.
- No concurrent target workers.
- One full iteration checks every target in order.
- For each target, create a fresh Playwright `context` and `page`, run the check, then close them immediately.
- After all targets are checked, wait for the next iteration interval.

This gives a stable MVP model:

- simpler debugging than async scheduling;
- no empty tabs or windows kept open between checks;
- less shared browser state between different targets;
- linear, readable log output.

## Configuration

The application reads `config.yaml` on startup.

Example shape:

```yaml
browser:
  headless: true

scheduler:
  interval_sec: 21600
  global_jitter_sec: 1200

scanner:
  max_items_to_scan: 30

logging:
  file: logs/avito-monitor.log

telegram:
  bot_token_env: TELEGRAM_BOT_TOKEN
  chat_id_env: TELEGRAM_CHAT_ID
  topic_id_env: TELEGRAM_TOPIC_ID

targets:
  - name: avito_shvertbot
    url: "https://www.avito.ru/all/transport?context=..."
```

Rules:

- `scheduler.interval_sec` is the delay between full iterations over all targets.
- `scheduler.global_jitter_sec` is the random delay between neighboring target checks inside one iteration.
- `logging.file` configures the log file location.
- `targets[]` contain only `name` and `url`.
- New or changed targets are applied only after restarting the application.

## Path Resolution

The application must not depend on the current working directory.

Rules:

1. Determine `project root` from the location of `app/main.py`.
2. If `--config` is not provided, use `<project root>/config.yaml`.
3. If `--state` is not provided, use `<project root>/data/state.json`.
4. If `logging.file` is relative, resolve it from `project root`.
5. If a CLI path argument is absolute, use it as is.
6. If a CLI path argument is relative, resolve it from `project root`.

This ensures IDE launches do not break path resolution just because the `launch directory` differs from the `project root`.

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
- `url_id`

The stored list represents the latest scanned top slice of results, limited by `scanner.max_items_to_scan`.

## Listing Identity And Comparison

For MVP, each listing has a derived `url_id`, computed as the `url` substring from the start up to the first `?` character.

For MVP, the unique comparison key is `url_id`, not the full `url`.

The page script extracts from each listing card:

- `title`
- `price`
- `location`
- absolute listing URL derived from the relative `href`
- `url_id` derived from the absolute listing URL by truncating everything from the first `?` onward

Comparison algorithm:

1. Open the configured search URL.
2. Ensure sorting is set to `По дате`.
3. Read the top `max_items_to_scan` cards in displayed order.
4. If the target is not initialized or has no stored items:
   - store the current slice as baseline;
   - mark the target initialized;
   - do not send notifications.
5. Otherwise, walk the current slice from top to bottom and collect a contiguous prefix of items whose `url_id` is not present in stored items.
6. Stop at the first known `url_id`.
7. If the prefix is non-empty, treat it as the set of newly appeared top listings.
8. Removed old listings do not produce notifications.
9. After a successful notification send, replace stored items with the current scanned slice.

This model assumes Avito search results are sorted with newest items first.

## Browser Automation Behavior

The Avito Playwright scenario for MVP does the following:

1. Create a fresh page for the current target.
2. Navigate to the target URL.
3. Wait for the results area to render.
4. Check for anti-bot or restricted-access pages.
5. Find the sort control through `span[data-marker="sort/title"]`.
6. If the sort is not `По дате`, switch it to `По дате` and wait for the page to refresh.
7. Read listing cards from the page.
8. Return normalized listing objects to the scanner.

Additional behavior:

- Add short random pauses of 1-4 seconds before active browser actions.
- Do not treat the literal text `captcha` as a block detector, because it may appear on normal result pages.
- Detect anti-bot pages only through more specific markers such as restricted access or suspicious activity messages.

## Scheduling Model

The scheduling model is fully sequential:

1. Start an iteration.
2. For each target in order:
   - create `context/page`;
   - run one check;
   - close `page/context`;
   - wait `random(1..global_jitter_sec)` before the next target, except after the last one.
3. After the last target, wait `scheduler.interval_sec`.
4. Repeat until shutdown.

This makes execution easier to understand and debug than an async worker model.

## Telegram Notification Model

Notifications use direct HTTP requests to Telegram Bot API. No Telegram library or separate bot service is used.

When new items are found for a target, the app sends one summary message for that target and check.

Each item in the summary includes:

- title
- price
- location
- absolute URL

If no new items are found, no notification is sent.

The app supports:

- direct chat delivery through `chat_id`
- optional topic delivery through `message_thread_id`

`message_thread_id` is included only when the configured topic value is non-empty.

## Failure Handling

The application should be allowed to fail locally per target check, but it should not crash the whole process under normal recoverable errors.

Rules:

- Every target check runs inside `try/except`.
- Errors are logged with target context.
- Failure of one target must not stop the rest of the current iteration.
- State write failures are logged separately.
- If a check finds new items but Telegram notification fails, state for that target is not updated, so the notification opportunity is not lost.
- Unhandled exceptions at app boundaries should be minimized and logged.

## Logging

MVP logging should go to a file and be explicit:

- application startup;
- resolved project root;
- resolved config/state/log file paths;
- iteration start and finish;
- per-target check start;
- page navigation;
- sort normalization actions;
- anti-bot detection;
- number of cards scanned;
- number of new items found;
- Telegram send success or failure;
- state read/write failures.

## File Layout

Project structure:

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
logs/
  avito-monitor.log
README.md
docs/
  superpowers/
    specs/
      2026-04-29-avito-monitor-design.md
    gaps/
      2026-04-29-avito-monitor-gap-register.md
```

Responsibilities:

- `main.py`: startup, path resolution, file logging, Playwright lifecycle.
- `config.py`: config loading and validation.
- `models.py`: typed data structures.
- `storage.py`: persistent JSON state read/write.
- `scheduler.py`: sequential iteration loop and between-target delays.
- `scanner.py`: target check orchestration.
- `avito_page.py`: Avito-specific Playwright scenario.
- `notifier.py`: Telegram Bot API HTTP client.

## Testing Strategy

For MVP, focus on high-value tests around deterministic logic:

- config parsing and validation;
- path resolution from project root;
- state persistence;
- top-prefix comparison logic;
- first-run suppression behavior;
- state update only after successful notification;
- notification payload formatting including optional topic delivery.

Browser automation can be covered by manual verification first, because the selector layer is site-specific and likely to change.

## Operational Behavior

- Operators edit `config.yaml` to add or modify targets.
- Changes take effect only after process restart.
- `data/state.json` must be kept between restarts.
- Missing Telegram environment variables should produce a clear startup error unless direct config values are used.
- The application is expected to be launched from IDEs as well as terminals, so `launch directory` differences must not affect default file resolution.

## Gap Register Reference

Known MVP gaps are tracked in:

- `docs/superpowers/gaps/2026-04-29-avito-monitor-gap-register.md`
