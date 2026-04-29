# Avito Monitor MVP Gap Register

**Date:** 2026-04-29

## Open Gaps

1. **Telegram credentials are intentionally unspecified**
   - `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID` values are not requested in planning.
   - The implementation will document required environment variables and startup behavior.

2. **Listing identity uses `title` only**
   - Different listings can share the same title.
   - This can cause false negatives or incorrect deduplication.
   - Accepted for MVP by user choice.

3. **Avito selectors may change**
   - The page-reading logic depends on current DOM structure and sort control behavior.
   - Selector maintenance is expected if Avito changes markup.

4. **Serialized checks can delay some targets**
   - Because one global `asyncio.Lock` serializes browser work, a slow check can postpone the next ready target.
   - Accepted for MVP because the number of targets is expected to be small.

5. **Top-prefix comparison assumes stable newest-first ordering**
   - The algorithm assumes `По дате` gives a reliable "newest on top" order.
   - If Avito inserts promoted or reordered cards, detection quality may degrade.

6. **No runtime config reload**
   - Target additions or interval changes require process restart.
   - Accepted as an explicit MVP tradeoff.
