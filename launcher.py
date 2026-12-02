"""Windows system tray launcher for the scraper.

Features:
- Runs in Windows system tray via pystray and Pillow (supports pythonw.exe without console window).
- Automatically starts scraper 'python -m app.main' in a visible external console window (cmd.exe /k)
  using .venv Python if available.
- Context menu: Start, Stop, Restart, Open config (notepad.exe), Exit.
- Graceful child process tree termination via 'taskkill /T /F'.
- Startup auto-run shortcut management in shell:startup.
"""

from __future__ import annotations

import argparse
import ctypes
from ctypes import wintypes
import os
from pathlib import Path
import subprocess
import sys
import threading
from typing import Optional

from PIL import Image, ImageDraw
import pystray


PROJECT_ROOT = Path(__file__).resolve().parent
SHORTCUT_NAME = "AvitoScrapperTray.lnk"
CREATE_NEW_CONSOLE = 0x00000010
CREATE_NO_WINDOW = 0x08000000
MUTEX_NAME = r"Local\AvitoScrapperTrayLauncher"
ERROR_ALREADY_EXISTS = 183
ERROR_ACCESS_DENIED = 5


class SingleInstanceMutex:
    """Windows named mutex guard preventing multiple tray launcher instances."""

    def __init__(self, name: str = MUTEX_NAME) -> None:
        self.name = name
        self._handle: Optional[int] = None
        self._kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self._kernel32.CreateMutexW.argtypes = [
            wintypes.LPVOID,
            wintypes.BOOL,
            wintypes.LPCWSTR,
        ]
        self._kernel32.CreateMutexW.restype = wintypes.HANDLE
        self._kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
        self._kernel32.CloseHandle.restype = wintypes.BOOL

    def acquire(self) -> bool:
        if self._handle is not None:
            return True

        ctypes.set_last_error(0)
        handle = self._kernel32.CreateMutexW(None, False, self.name)
        last_error = ctypes.get_last_error()

        if not handle:
            if last_error == ERROR_ACCESS_DENIED:
                return False
            raise ctypes.WinError(last_error)

        if last_error == ERROR_ALREADY_EXISTS:
            self._kernel32.CloseHandle(handle)
            return False

        self._handle = handle
        return True

    def release(self) -> None:
        if self._handle is not None:
            self._kernel32.CloseHandle(self._handle)
            self._handle = None

    def __enter__(self) -> "SingleInstanceMutex":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.release()


def get_project_python() -> Path:
    """Resolve Python interpreter. Prefer .venv/Scripts/python.exe, fallback to sys.executable."""
    venv_python = PROJECT_ROOT / ".venv" / "Scripts" / "python.exe"
    if venv_python.exists():
        return venv_python
    return Path(sys.executable)


def get_launcher_pythonw() -> Path:
    """Resolve pythonw.exe for windowless launcher execution."""
    current = Path(sys.executable)
    if current.name.lower() == "pythonw.exe":
        return current

    venv_pythonw = PROJECT_ROOT / ".venv" / "Scripts" / "pythonw.exe"
    if venv_pythonw.exists():
        return venv_pythonw

    pythonw_candidate = current.with_name("pythonw.exe")
    if pythonw_candidate.exists():
        return pythonw_candidate

    return current


def resolve_config_path() -> Optional[Path]:
    """Find configuration file in order: config.yaml, config.json, .env."""
    candidates = ["config.yaml", "config.json", ".env"]
    for name in candidates:
        candidate = PROJECT_ROOT / name
        if candidate.exists():
            return candidate
    return None


def launcher_log(message: str) -> None:
    """Append launcher setup and process errors to a project-local log."""
    try:
        log_path = PROJECT_ROOT / "logs" / "launcher.log"
        log_path.parent.mkdir(parents=True, exist_ok=True)
        with log_path.open("a", encoding="utf-8") as handle:
            from datetime import datetime

            handle.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} {message}\n")
    except Exception:
        pass


def ensure_playwright_chromium(python_bin: Path) -> bool:
    """Install the Playwright Chromium binary once when it is missing."""
    probe = subprocess.run(
        [
            str(python_bin),
            "-c",
            "from playwright.sync_api import sync_playwright; "
            "p=sync_playwright().start(); print(p.chromium.executable_path); p.stop()",
        ],
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
        creationflags=CREATE_NO_WINDOW,
    )
    executable = Path(probe.stdout.strip()) if probe.returncode == 0 else None
    if executable is not None and executable.exists():
        return True

    launcher_log(
        "Playwright Chromium is missing; starting automatic installation in the user profile"
    )
    install = subprocess.run(
        [str(python_bin), "-m", "playwright", "install", "chromium"],
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
        creationflags=CREATE_NO_WINDOW,
    )
    if install.returncode != 0:
        launcher_log(
            "Playwright Chromium installation failed: "
            f"{install.stderr.strip() or install.stdout.strip()}"
        )
        return False

    launcher_log("Playwright Chromium installation completed")
    return True


def get_startup_folder() -> Path:
    """Get Windows Startup directory (shell:startup)."""
    try:
        buf = ctypes.create_unicode_buffer(wintypes.MAX_PATH)
        csidl_startup = 7  # CSIDL_STARTUP
        if ctypes.windll.shell32.SHGetFolderPathW(None, csidl_startup, None, 0, buf) == 0:
            folder = Path(buf.value)
            if folder.exists():
                return folder
    except Exception:
        pass

    appdata = os.environ.get("APPDATA")
    if appdata:
        folder = Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"
        if folder.exists():
            return folder

    return Path(os.path.expanduser(r"~\AppData\Roaming\Microsoft\Windows\Start Menu\Programs\Startup"))


def get_startup_shortcut_path() -> Path:
    return get_startup_folder() / SHORTCUT_NAME


def is_autostart_enabled() -> bool:
    return get_startup_shortcut_path().exists()


def create_tray_image(size: int = 64) -> Image.Image:
    """Generate a high-quality tray icon image."""
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    draw.ellipse((2, 2, size - 2, size - 2), fill=(18, 120, 240, 255))
    draw.ellipse((4, 4, size - 4, size - 4), fill=(0, 168, 204, 255))

    margin = size // 5
    draw.polygon(
        [
            (size // 2, margin),
            (size - margin, size - margin),
            (margin, size - margin),
        ],
        fill=(255, 255, 255, 255),
    )
    inner_top = margin + size // 4
    inner_bottom = size - margin - size // 8
    draw.polygon(
        [
            (size // 2, inner_top),
            (size // 2 + size // 8, inner_bottom),
            (size // 2 - size // 8, inner_bottom),
        ],
        fill=(0, 168, 204, 255),
    )
    return img


def ensure_icon_file() -> Path:
    """Ensure an .ico file exists on disk for Windows shortcuts."""
    icon_path = PROJECT_ROOT / "data" / "tray_icon.ico"
    try:
        if not icon_path.exists():
            icon_path.parent.mkdir(parents=True, exist_ok=True)
            img = create_tray_image(64)
            img.save(str(icon_path), format="ICO")
    except Exception:
        pass
    return icon_path


def create_startup_shortcut() -> bool:
    """Create shortcut in shell:startup pointing to pythonw.exe launcher.py."""
    startup_dir = get_startup_folder()
    startup_dir.mkdir(parents=True, exist_ok=True)
    shortcut_path = startup_dir / SHORTCUT_NAME

    target_pythonw = str(get_launcher_pythonw().resolve())
    launcher_script = str((PROJECT_ROOT / "launcher.py").resolve())
    work_dir = str(PROJECT_ROOT.resolve())
    icon_path = str(ensure_icon_file().resolve())

    # Try win32com first
    try:
        import win32com.client  # type: ignore

        shell = win32com.client.Dispatch("WScript.Shell")
        shortcut = shell.CreateShortcut(str(shortcut_path))
        shortcut.TargetPath = target_pythonw
        shortcut.Arguments = f'"{launcher_script}"'
        shortcut.WorkingDirectory = work_dir
        shortcut.Description = "Avito Scrapper Tray Launcher"
        if Path(icon_path).exists():
            shortcut.IconLocation = f"{icon_path},0"
        shortcut.Save()
        return shortcut_path.exists()
    except Exception:
        pass

    # Fallback to PowerShell
    try:
        ps_commands = [
            "$ws = New-Object -ComObject WScript.Shell;",
            f"$s = $ws.CreateShortcut('{str(shortcut_path)}');",
            f"$s.TargetPath = '{target_pythonw}';",
            '$s.Arguments = ' + repr(chr(34) + launcher_script + chr(34)) + ';',
            f"$s.WorkingDirectory = '{work_dir}';",
            "$s.Description = 'Avito Scrapper Tray Launcher';",
        ]
        if Path(icon_path).exists():
            ps_commands.append(f"$s.IconLocation = '{icon_path},0';")
        ps_commands.append("$s.Save();")

        cmd = ["powershell", "-NoProfile", "-NonInteractive", "-Command", " ".join(ps_commands)]
        res = subprocess.run(cmd, capture_output=True, text=True, creationflags=0x08000000)
        return res.returncode == 0 and shortcut_path.exists()
    except Exception:
        return False


def remove_startup_shortcut() -> bool:
    """Remove shortcut from shell:startup."""
    shortcut_path = get_startup_shortcut_path()
    try:
        if shortcut_path.exists():
            shortcut_path.unlink()
        return not shortcut_path.exists()
    except Exception:
        return False


class ScraperProcessManager:
    """Manages the background scraper console process."""

    def __init__(self, project_root: Path = PROJECT_ROOT) -> None:
        self.project_root = project_root
        self.process: Optional[subprocess.Popen] = None
        self.lock = threading.Lock()

    def is_running(self) -> bool:
        with self.lock:
            if self.process is None:
                return False
            poll_code = self.process.poll()
            if poll_code is not None:
                self.process = None
                return False
            return True

    def start(self) -> bool:
        """Start python -m app.main in a visible external cmd.exe window."""
        with self.lock:
            if self.process is not None and self.process.poll() is None:
                return True

            python_bin = get_project_python()
            if not python_bin.exists():
                launcher_log(f"Project Python was not found: {python_bin}")
                return False
            if not ensure_playwright_chromium(python_bin):
                launcher_log("Scraper start cancelled because Playwright setup failed")
                return False
            cmd_command = f'title Avito Scrapper Console && "{str(python_bin)}" -m app.main'
            cmd_line = f'cmd.exe /k "{cmd_command}"'

            try:
                self.process = subprocess.Popen(
                    cmd_line,
                    cwd=str(self.project_root),
                    creationflags=CREATE_NEW_CONSOLE,
                )
                return True
            except Exception as exc:
                print(f"[Launcher] Failed to start scraper: {exc}", file=sys.stderr)
                self.process = None
                return False

    def stop(self) -> bool:
        """Kill the scraper process and all child processes using taskkill /T /F."""
        with self.lock:
            if self.process is None:
                return True

            pid = self.process.pid
            try:
                # /T kills child tree, /F forces termination
                subprocess.run(
                    ["taskkill", "/PID", str(pid), "/T", "/F"],
                    capture_output=True,
                    creationflags=0x08000000,  # CREATE_NO_WINDOW
                )
            except Exception as exc:
                print(f"[Launcher] taskkill error for PID {pid}: {exc}", file=sys.stderr)

            try:
                self.process.terminate()
            except Exception:
                pass

            self.process = None
            return True

    def restart(self) -> bool:
        self.stop()
        return self.start()


class TrayApp:
    """System tray application wrapper."""

    def __init__(self, manager: ScraperProcessManager, auto_create_shortcut: bool = True) -> None:
        self.manager = manager
        self.icon: Optional[pystray.Icon] = None
        self.auto_create_shortcut = auto_create_shortcut

    def open_config(self) -> None:
        cfg = resolve_config_path()
        if cfg and cfg.exists():
            subprocess.Popen(["notepad.exe", str(cfg.resolve())])
        else:
            example = PROJECT_ROOT / "config.yaml.example"
            target = PROJECT_ROOT / "config.yaml"
            if not target.exists() and example.exists():
                try:
                    target.write_text(example.read_text(encoding="utf-8"), encoding="utf-8")
                except Exception:
                    pass
            if target.exists():
                subprocess.Popen(["notepad.exe", str(target.resolve())])

    def action_start(self, icon: pystray.Icon, item: pystray.MenuItem) -> None:
        self.manager.start()
        self.update_title()

    def action_stop(self, icon: pystray.Icon, item: pystray.MenuItem) -> None:
        self.manager.stop()
        self.update_title()

    def action_restart(self, icon: pystray.Icon, item: pystray.MenuItem) -> None:
        self.manager.restart()
        self.update_title()

    def action_open_config(self, icon: pystray.Icon, item: pystray.MenuItem) -> None:
        self.open_config()

    def action_toggle_autostart(self, icon: pystray.Icon, item: pystray.MenuItem) -> None:
        if is_autostart_enabled():
            remove_startup_shortcut()
        else:
            create_startup_shortcut()

    def action_exit(self, icon: pystray.Icon, item: pystray.MenuItem) -> None:
        self.manager.stop()
        if self.icon is not None:
            self.icon.stop()

    def update_title(self) -> None:
        if self.icon is not None:
            status = "Работает" if self.manager.is_running() else "Остановлен"
            self.icon.title = f"Avito Scrapper ({status})"

    def build_menu(self) -> pystray.Menu:
        return pystray.Menu(
            pystray.MenuItem(
                "Запустить",
                self.action_start,
                enabled=lambda item: not self.manager.is_running(),
            ),
            pystray.MenuItem(
                "Остановить",
                self.action_stop,
                enabled=lambda item: self.manager.is_running(),
            ),
            pystray.MenuItem(
                "Перезапустить",
                self.action_restart,
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                "Открыть конфиг",
                self.action_open_config,
            ),
            pystray.MenuItem(
                "Автозагрузка Windows",
                self.action_toggle_autostart,
                checked=lambda item: is_autostart_enabled(),
            ),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem(
                "Выход",
                self.action_exit,
            ),
        )

    def run(self) -> None:
        ensure_icon_file()
        if self.auto_create_shortcut:
            create_startup_shortcut()

        self.manager.start()

        image = create_tray_image(64)
        status = "Работает" if self.manager.is_running() else "Остановлен"
        self.icon = pystray.Icon(
            name="avito_scrapper_tray",
            icon=image,
            title=f"Avito Scrapper ({status})",
            menu=self.build_menu(),
        )
        self.icon.run()


def main() -> int:
    parser = argparse.ArgumentParser(description="Avito Scrapper Tray Launcher")
    parser.add_argument("--install-autostart", action="store_true", help="Install shortcut into shell:startup and exit")
    parser.add_argument("--uninstall-autostart", action="store_true", help="Remove shortcut from shell:startup and exit")
    parser.add_argument("--no-autostart-install", action="store_true", help="Do not auto-create shortcut on startup")
    args = parser.parse_args()

    if args.install_autostart:
        success = create_startup_shortcut()
        print(f"Startup shortcut created: {success} at {get_startup_shortcut_path()}")
        return 0 if success else 1

    if args.uninstall_autostart:
        success = remove_startup_shortcut()
        print(f"Startup shortcut removed: {success}")
        return 0 if success else 1

    with SingleInstanceMutex() as instance_guard:
        if not instance_guard.acquire():
            if sys.stderr is not None:
                print("[Launcher] Another instance is already running.", file=sys.stderr)
            return 0

        manager = ScraperProcessManager(PROJECT_ROOT)
        app = TrayApp(manager=manager, auto_create_shortcut=not args.no_autostart_install)
        app.run()
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
