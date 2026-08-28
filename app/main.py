import asyncio
import json
import os
import sys
import threading
import time as time_module
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo, available_timezones

import customtkinter as ctk
import requests
import pystray
from PIL import Image, ImageDraw
import websockets

try:
    import win32com.client
except ImportError:
    win32com = None


APP_NAME = "TrueConf Hello"
BASE_URL = "https://trueconf.zarnitza.tech"
WS_URL = "wss://trueconf.zarnitza.tech/websocket/?prevCID=98eae990-055f-4526-afda-ab8adf9d6db0"
APP_ID = "EC332C6A5E6F941D70A885E9CED4263D"
CLIENT_ID = "trueconf_server_users"
DEFAULT_TZ = "Europe/Moscow"
DEFAULT_SEND_TIME = "09:00"
DEFAULT_MESSAGE = "Здраствуйте, приступил к работе"
CHATIDMARAT = "43b9493fb0ff2f8fb9d35d02ce882638f871a810"
EMAILMARAT = "latipov_ma@trueconf.zarnitza.tech"


APPDATA = Path(os.environ.get("APPDATA", Path.home()))
DATA_DIR = APPDATA / "Hello"
CONFIG_FILE = DATA_DIR / "config.json"


def default_config():
    return {
        "username": "",
        "password": "",
        "message": DEFAULT_MESSAGE,
        "send_time": DEFAULT_SEND_TIME,
        "timezone": DEFAULT_TZ,
        "autostart": False,
    }


def load_config():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if not CONFIG_FILE.exists():
        return default_config()
    try:
        data = json.loads(CONFIG_FILE.read_text(encoding="utf-8"))
        cfg = default_config()
        cfg.update(data)
        return cfg
    except Exception:
        return default_config()


def save_config(cfg):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    CONFIG_FILE.write_text(
        json.dumps(cfg, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def parse_send_time(value):
    return datetime.strptime(value.strip(), "%H:%M").time()


def next_run(send_time, timezone_name):
    tz = ZoneInfo(timezone_name)
    now = datetime.now(tz)
    target_time = parse_send_time(send_time)

    target = datetime.combine(now.date(), target_time, tzinfo=tz)

    if now >= target:
        target += timedelta(days=1)

    while target.weekday() >= 5:
        target += timedelta(days=1)

    return target


def format_remaining(delta):
    total = max(0, int(delta.total_seconds()))
    days, rem = divmod(total, 86400)
    hours, rem = divmod(rem, 3600)
    minutes, seconds = divmod(rem, 60)
    if days:
        return f"{days} д {hours:02d}:{minutes:02d}:{seconds:02d}"
    return f"{hours:02d}:{minutes:02d}:{seconds:02d}"


def create_tray_icon():
    img = Image.new("RGBA", (64, 64), (30, 30, 30, 255))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((7, 7, 57, 57), radius=12, fill=(40, 130, 220, 255))
    d.ellipse((18, 18, 46, 46), outline="white", width=4)
    d.line((32, 32, 32, 22), fill="white", width=4)
    d.line((32, 32, 41, 37), fill="white", width=4)
    return img


class TrueConfClient:
    def __init__(self, username, password, message):
        self.username = username
        self.password = password
        self.message = message

    def get_jwt(self):
        headers = {
            "accept": "application/json, text/plain, */*",
            "accept-language": "ru;q=0.7",
            "content-type": "application/json",
            "referer": f"{BASE_URL}/",
        }

        session = requests.Session()
        session.headers.update(headers)

        oauth_url = f"{BASE_URL}/api/v4/oauth2/token"
        payload = {
            "grant_type": "password",
            "client_id": CLIENT_ID,
            "username": self.username,
            "password": self.password,
        }

        response = session.post(oauth_url, json=payload, timeout=30)
        response.raise_for_status()

        access_token = response.json().get("access_token")
        if not access_token:
            raise RuntimeError("OAuth2 не вернул access_token")

        session.headers.update({"Authorization": f"Bearer {access_token}"})
        session.cookies.set(
            "ATID",
            access_token,
            domain="trueconf.zarnitza.tech",
            path="/",
        )

        auth_url = f"{BASE_URL}/bridge/api/client/v1/auth/web_rest_api_token"
        auth_payload = {
            "client_id": CLIENT_ID,
            "token": access_token,
        }

        response = session.post(auth_url, json=auth_payload, timeout=30)
        response.raise_for_status()
        authorization_code = response.json()["authorization_code"]

        token_url = f"{BASE_URL}/bridge/api/client/v1/auth/token"
        token_payload = {
            "client_id": CLIENT_ID,
            "grant_type": "authorization_code",
            "code": authorization_code,
        }

        response = session.post(token_url, json=token_payload, timeout=30)
        response.raise_for_status()
        return response.json()["access_token"]

    async def send_async(self, jwt_token):
        async with websockets.connect(WS_URL, open_timeout=30) as websocket:
            messages = [
                json.dumps({
                    "AppID": APP_ID,
                    "method": "loginUser",
                    "login": self.username,
                    "credentialsType": 0,
                    "chatV2Enabled": True,
                    "browser": (
                        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                        "AppleWebKit/537.36 (KHTML, like Gecko) "
                        "Chrome/151.0.0.0 Safari/537.36"
                    ),
                    "appLang": "ru",
                    "appVersion": "5.1.0",
                    "appName": "TrueConf WebClient",
                    "credentials": jwt_token,
                }),
                '{"method":"FileUploadLimits"}',
                json.dumps({
                    "method": "clientInfo",
                    "appVersion": "5.1.0",
                    "device": {
                        "model": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                                  "AppleWebKit/537.36 Chrome/151.0.0.0 "
                                  "Safari/537.36",
                        "isMobile": False,
                    },
                    "hardware": {
                        "cpu": [{
                            "bitness": "64",
                            "architecture": "x86",
                            "cores": 16,
                            "vendor": "",
                            "model": "",
                        }],
                        "gpu": [{
                            "architecture": "",
                            "vendor": "Google Inc. (NVIDIA)",
                            "model": (
                                "Super puper 8090"
                                "(0x00001234) Direct3D11 vs_10_0 ps_10_0, D8D20)"
                            ),
                        }],
                        "totalRAM": 8192,
                    },
                    "platform": {"name": "Windows", "version": "20.0.0"},
                    "runtime": {
                        "type": 0,
                        "name": "Not=A?Brand",
                        "version": "99.0.0.0",
                    },
                }),
                json.dumps({
                    "method": "ChatV2",
                    "sn": 18,
                    "containerType": 0,
                    "messageType": 14,
                    "payload": {
                        "chatId": f"{CHATIDMARAT}",
                        "to": f"{EMAILMARAT}",
                        "type": 200,
                        "content": {"text": self.message},
                    },
                }),
            ]

            for message in messages:
                await websocket.send(message)
                await websocket.recv()

    def send(self):
        jwt = self.get_jwt()
        asyncio.run(self.send_async(jwt))


def startup_shortcut_path():
    return (
        Path(os.environ["APPDATA"])
        / "Microsoft"
        / "Windows"
        / "Start Menu"
        / "Programs"
        / "Startup"
        / f"{APP_NAME}.lnk"
    )


def executable_path():
    if getattr(sys, "frozen", False):
        return Path(sys.executable)
    return Path(__file__).resolve().parent.parent / "run_dev.bat"


def set_autostart(enabled):
    path = startup_shortcut_path()
    if not enabled:
        if path.exists():
            path.unlink()
        return

    if win32com is None:
        raise RuntimeError("Для автозапуска нужен pywin32")

    shell = win32com.client.Dispatch("WScript.Shell")
    shortcut = shell.CreateShortCut(str(path))
    shortcut.Targetpath = str(executable_path())
    shortcut.WorkingDirectory = str(executable_path().parent)
    shortcut.IconLocation = str(executable_path())
    shortcut.save()


class SchedulerApp(ctk.CTk):
    def __init__(self):
        super().__init__()

        self.cfg = load_config()
        self.tray = None
        self.allow_close = False
        self.worker_running = False
        self.status_text = "Готово"

        ctk.set_appearance_mode("dark")
        ctk.set_default_color_theme("blue")

        self.title(APP_NAME)
        self.geometry("900x600")
        self.minsize(780, 520)
        self.protocol("WM_DELETE_WINDOW", self.hide_to_tray)

        self.build_ui()
        self.refresh_countdown()

        threading.Thread(
            target=self.scheduler_loop,
            daemon=True,
        ).start()

        self.setup_tray()

    def build_ui(self):
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)

        sidebar = ctk.CTkFrame(self, width=220, corner_radius=0)
        sidebar.grid(row=0, column=0, sticky="nsew")
        sidebar.grid_propagate(False)

        ctk.CTkLabel(
            sidebar,
            text="Hello ✋",
            font=ctk.CTkFont(size=26, weight="bold"),
        ).pack(pady=(40, 50))

        ctk.CTkButton(
            sidebar,
            text="Главная",
            command=self.show_home,
            height=42,
        ).pack(fill="x", padx=20, pady=8)

        ctk.CTkButton(
            sidebar,
            text="Настройки",
            command=self.show_settings,
            height=42,
        ).pack(fill="x", padx=20, pady=8)

        self.content = ctk.CTkFrame(self, corner_radius=0)
        self.content.grid(row=0, column=1, sticky="nsew", padx=1, pady=1)
        self.content.grid_columnconfigure(0, weight=1)

        self.show_home()

    def clear_content(self):
        for widget in self.content.winfo_children():
            widget.destroy()

        self.countdown_label = None
        self.next_run_label = None
        self.status_label = None

    def show_home(self):
        self.clear_content()

        ctk.CTkLabel(
            self.content,
            text="Следующая отправка",
            font=ctk.CTkFont(size=30, weight="bold"),
        ).grid(row=0, column=0, pady=(70, 15))

        self.countdown_label = ctk.CTkLabel(
            self.content,
            text="--:--:--",
            font=ctk.CTkFont(size=64, weight="bold"),
        )
        self.countdown_label.grid(row=1, column=0, pady=10)

        self.next_run_label = ctk.CTkLabel(
            self.content,
            text="",
            font=ctk.CTkFont(size=17),
        )
        self.next_run_label.grid(row=2, column=0, pady=10)

        self.status_label = ctk.CTkLabel(
            self.content,
            text=self.status_text,
            font=ctk.CTkFont(size=15),
        )
        self.status_label.grid(row=3, column=0, pady=25)

        ctk.CTkButton(
            self.content,
            text="Отправить сейчас",
            command=self.send_now,
            width=220,
            height=42,
        ).grid(row=4, column=0, pady=20)

    def show_settings(self):
        self.clear_content()

        ctk.CTkLabel(
            self.content,
            text="Настройки",
            font=ctk.CTkFont(size=30, weight="bold"),
        ).grid(row=0, column=0, pady=(35, 25))

        form = ctk.CTkFrame(self.content)
        form.grid(row=1, column=0, padx=40, sticky="ew")
        form.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(form, text="Логин").grid(row=0, column=0, padx=15, pady=12, sticky="w")
        self.username_entry = ctk.CTkEntry(form)
        self.username_entry.grid(row=0, column=1, padx=15, pady=12, sticky="ew")
        self.username_entry.insert(0, self.cfg["username"])

        ctk.CTkLabel(form, text="Пароль").grid(row=1, column=0, padx=15, pady=12, sticky="w")
        self.password_entry = ctk.CTkEntry(form, show="•")
        self.password_entry.grid(row=1, column=1, padx=15, pady=12, sticky="ew")
        self.password_entry.insert(0, self.cfg["password"])

        ctk.CTkLabel(form, text="Сообщение").grid(row=2, column=0, padx=15, pady=12, sticky="w")
        self.message_entry = ctk.CTkEntry(form)
        self.message_entry.grid(row=2, column=1, padx=15, pady=12, sticky="ew")
        self.message_entry.insert(0, self.cfg["message"])

        ctk.CTkLabel(form, text="Время").grid(row=3, column=0, padx=15, pady=12, sticky="w")
        self.time_entry = ctk.CTkEntry(form)
        self.time_entry.grid(row=3, column=1, padx=15, pady=12, sticky="ew")
        self.time_entry.insert(0, self.cfg["send_time"])

        ctk.CTkLabel(form, text="Часовой пояс").grid(row=4, column=0, padx=15, pady=12, sticky="w")

        zones = sorted(
            z for z in available_timezones()
            if "/" in z and not z.startswith(("Etc/", "posix/", "right/"))
        )
        if DEFAULT_TZ not in zones:
            zones.append(DEFAULT_TZ)

        self.tz_combo = ctk.CTkComboBox(
            form,
            values=zones,
            width=300,
        )
        self.tz_combo.grid(row=4, column=1, padx=15, pady=12, sticky="ew")
        self.tz_combo.set(self.cfg["timezone"])

        self.autostart_var = ctk.BooleanVar(value=self.cfg["autostart"])
        ctk.CTkCheckBox(
            form,
            text="Запускать приложение вместе с Windows",
            variable=self.autostart_var,
        ).grid(row=5, column=1, padx=15, pady=15, sticky="w")

        ctk.CTkLabel(
            self.content,
            text="Формат времени: HH:MM, например 09:00",
        ).grid(row=2, column=0, pady=(12, 4))

        ctk.CTkButton(
            self.content,
            text="Сохранить",
            command=self.save_settings,
            width=220,
            height=42,
        ).grid(row=3, column=0, pady=20)

    def save_settings(self):
        try:
            parse_send_time(self.time_entry.get())
            ZoneInfo(self.tz_combo.get())
        except Exception:
            self.set_status("Ошибка: проверьте время и часовой пояс")
            return

        self.cfg.update({
            "username": self.username_entry.get(),
            "password": self.password_entry.get(),
            "message": self.message_entry.get(),
            "send_time": self.time_entry.get(),
            "timezone": self.tz_combo.get(),
            "autostart": bool(self.autostart_var.get()),
        })

        try:
            set_autostart(self.cfg["autostart"])
            save_config(self.cfg)
            self.set_status("Настройки сохранены")
            self.show_home()
        except Exception as exc:
            self.set_status(f"Не удалось сохранить: {exc}")

    def set_status(self, text):
        self.status_text = text
        label = getattr(self, "status_label", None)
        if label and label.winfo_exists():
            self.status_label.configure(text=text)

    def refresh_countdown(self):
        if getattr(self, "_destroyed", False):
            return

        try:
            target = next_run(
                self.cfg["send_time"],
                self.cfg["timezone"],
            )

            now = datetime.now(target.tzinfo)
            remaining = target - now

            label = getattr(self, "countdown_label", None)

            if label is not None:
                try:
                    if label.winfo_exists():
                        label.configure(
                            text=format_remaining(remaining)
                        )
                except Exception:
                    self.countdown_label = None

            next_label = getattr(self, "next_run_label", None)

            if next_label is not None:
                try:
                    if next_label.winfo_exists():
                        next_label.configure(
                            text=(
                                target.strftime("%d.%m.%Y %H:%M")
                                + f" ({self.cfg['timezone']})"
                            )
                        )
                except Exception:
                    self.next_run_label = None

            self.update_tray_tooltip()

        except Exception as exc:
            print(f"Ошибка countdown: {exc}")

        if not getattr(self, "_destroyed", False):
            self._countdown_after_id = self.after(
                1000,
                self.refresh_countdown,
            )

    def scheduler_loop(self):
        last_target = None

        while True:
            try:
                # 1. Берем актуальные настройки из self.cfg на момент итерации
                current_send_time = self.cfg["send_time"]
                current_timezone = self.cfg["timezone"]

                target = next_run(
                    current_send_time,
                    current_timezone,
                )

                target_key = target.isoformat()

                if target_key != last_target:
                    print(f"[Планировщик] Следующий запуск запланирован на: {target}")
                    
                    while True:
                        # 2. ПРОВЕРКА ИЗМЕНЕНИЙ: Если пользователь поменял настройки в GUI,
                        # актуальный target изменится. Прерываем этот цикл ожидания!
                        check_target = next_run(self.cfg["send_time"], self.cfg["timezone"])
                        if check_target.isoformat() != target_key:
                            print("[Планировщик] Настройки изменились! Пересчитываем таймер...")
                            break  # Выходим во внешний цикл для обновления target_key

                        now = datetime.now(target.tzinfo)
                        remaining = (target - now).total_seconds()

                        if remaining <= 0:
                            break

                        # Спим не больше остатка, но максимум 1 секунду
                        time_module.sleep(min(remaining, 1.0))

                    # 3. Проверяем, вышли ли мы потому что время пришло, 
                    # или потому что конфиг изменился
                    now = datetime.now(target.tzinfo)
                    if (target - now).total_seconds() <= 0:
                        print("[Планировщик] Время пришло, вызываем send_now()")
                        self.send_now()
                        last_target = target_key
                        time_module.sleep(2)
                    else:
                        # Если вышли по изменению настроек, не вызываем send_now(),
                        # а просто сбрасываем last_target, чтобы сразу подхватить новое время
                        last_target = None

                time_module.sleep(1)

            except Exception as exc:
                print(f"[Планировщик] Ошибка: {exc}")
                self.set_status(f"Ошибка планировщика: {exc}")
                time_module.sleep(10)

    def send_now(self):
        print(f"[send_now] Вызван. worker_running = {self.worker_running}")
        
        if self.worker_running:
            print("[send_now] ПРОПУСК: Отправка уже выполняется (worker_running=True)")
            return

        self.worker_running = True
        self.set_status("Отправка...")

        def worker():
            print("[send_now] Поток worker запущен")
            try:
                client = TrueConfClient(
                    self.cfg["username"],
                    self.cfg["password"],
                    self.cfg["message"],
                )
                print("[send_now] Выполняется client.send()...")
                client.send()
                print("[send_now] Успешно отправлено")
                self.after(0, lambda: self.set_status("Сообщение отправлено"))
            except Exception as exc:
                print(f"[send_now] Ошибка в потоке: {type(exc).__name__}: {exc}")
                self.after(
                    0,
                    lambda: self.set_status(
                        f"Ошибка отправки: {type(exc).__name__}: {exc}"
                    ),
                )
            finally:
                self.worker_running = False
                print("[send_now] Поток завершен, worker_running сброшен в False")

        threading.Thread(target=worker, daemon=True).start()

    def setup_tray(self):
        menu = pystray.Menu(
            pystray.MenuItem(
                "Открыть",
                lambda icon, item: self.show_from_tray(),
            ),
            pystray.MenuItem(
                "Выход",
                lambda icon, item: self.quit_app(),
            ),
        )

        self.tray = pystray.Icon(
            APP_NAME,
            create_tray_icon(),
            APP_NAME,
            menu,
        )

        threading.Thread(
            target=self.tray.run,
            daemon=True,
        ).start()

    def update_tray_tooltip(self):
        if not self.tray:
            return

        try:
            target = next_run(
                self.cfg["send_time"],
                self.cfg["timezone"],
            )
            now = datetime.now(target.tzinfo)
            remaining = target - now

            self.tray.title = (
                f"{APP_NAME}\n"
                f"До отправки: {format_remaining(remaining)}"
            )
        except Exception:
            self.tray.title = APP_NAME

    def hide_to_tray(self):
        self.withdraw()
        if self.tray:
            self.tray.visible = True

    def show_from_tray(self):
        self.after(0, self._show_from_tray)

    def _show_from_tray(self):
        self.deiconify()
        self.lift()
        self.focus_force()

    def quit_app(self):
        self.allow_close = True
        self._destroyed = True

        after_id = getattr(
            self,
            "_countdown_after_id",
            None,
        )

        if after_id is not None:
            try:
                self.after_cancel(after_id)
            except Exception:
                pass

            self._countdown_after_id = None

        if self.tray:
            try:
                self.tray.stop()
            except Exception:
                pass

        self.destroy()


def main():
    app = SchedulerApp()
    app.mainloop()


if __name__ == "__main__":
    main()
