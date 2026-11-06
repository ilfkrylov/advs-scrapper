# Advertisement scrapper

Simple Python monitor for classifieds websites search result pages.

## License

Available for personal, non-commercial use only under the [Personal Non-Commercial Use License](LICENSE).
Commercial or professional use, providing services to others, and redistribution require prior written permission
from the copyright holders, subject to the hosting-platform exception in the license. This is not an open-source license.

## Disclaimer

Users are solely responsible for ensuring their use complies with applicable laws and the terms and policies of the
classifieds websites they access. The authors do not authorize unlawful use and, to the extent permitted by law, accept
no liability for misuse or resulting consequences.

Support sites:

- Avito

## What it does

- reads targets from `config.yaml`
- opens Avito search pages with Playwright
- ensures sorting is `По дате`
- reads top listing cards
- suppresses notifications on first run for a new target
- stores seen listings in `data/state.json`
- sends one summary message per target check through direct Telegram Bot API HTTP requests
- writes runtime logs to a file

## Setup

1. Install dependencies:

```bash
python -m pip install -r requirements.txt
python -m playwright install chromium
```

2. Copy config:

```bash
copy config.yaml.example config.yaml
```

3. Set environment variables:

```powershell
$env:TELEGRAM_BOT_TOKEN="your-bot-token"
$env:TELEGRAM_CHAT_ID="your-chat-id"
$env:TELEGRAM_TOPIC_ID="your-topic-id"
```

## Запуск через трей (Launcher)

Для удобной работы в Windows без лишних окон используйте лаунчер в системном трее (возле часов):

```cmd
pythonw launcher.py
```

- **Иконка в трее**: лаунчер работает в фоновом режиме, а скрапер запускается в отдельном окне с логами.
- **Меню по правому клику**:
  - **Запустить / Остановить / Перезапустить** — управление скрапером.
  - **Открыть конфиг** — открывает файл настроек в Блокноте.
  - **Автозагрузка Windows** — переключатель автозапуска при включении компьютера.
  - **Выход** — завершение работы программы.

Управление автозагрузкой из командной строки:
```cmd
python launcher.py --install-autostart    # Включить автозапуск
python launcher.py --uninstall-autostart  # Отключить автозапуск
```

## Ручной запуск консоли

```bash
python -m app.main
```

## Notes

- Config changes apply after restart.
- A target is considered initialized after its first successful scan.
- Listing identity uses the title text only in this MVP.
- A failed Telegram send does not update stored state for new items.
- Paths are resolved from the project root, not the launch directory.
- `scheduler.interval_sec` is the delay between full iterations over all targets.
- `scheduler.global_jitter_sec` is the random delay between targets inside one iteration.
