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
- **Подготовка Chromium**: перед запуском скрапера лаунчер проверяет наличие браузера для установленной версии Playwright. Если браузер отсутствует, автоматически выполняется `python -m playwright install chromium` через Python проекта. При наличии `.venv\Scripts\python.exe` используется именно он.
- **Первый запуск после переноса**: после создания venv и установки `requirements.txt` достаточно запустить лаунчер. Для скачивания Chromium нужен интернет; запуск скрапера начнётся после завершения установки. Браузер хранится в профиле пользователя Windows (по умолчанию `%LOCALAPPDATA%\ms-playwright`), отдельно от Git-репозитория. При последующих запусках найденный браузер повторно не скачивается.
- **Логи подготовки**: сообщения об установке и её ошибках сохраняются в `logs/launcher.log`. При неудачной установке скрапер не запускается; устраните причину из лога и повторите запуск.
- **Консоль скрапера**: отдельное окно с рабочими логами сохраняется. Оно запускается через `cmd.exe /k` и остаётся открытым после завершения скрипта, чтобы можно было прочитать сообщения об ошибке.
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

При прямом запуске без лаунчера установите Chromium вручную один раз (и повторите установку после обновления Playwright, если требуемая версия браузера отсутствует):

```bash
python -m playwright install chromium
```

Затем запустите скрапер:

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
