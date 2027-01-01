"""Kaurava V · local Tk front end. All package work belongs to the supplied API.

For isolated tests construct Setup on an already withdrawn Tk root and pump
its event loop. Only main() displays a window. No installer runs on import.
"""
from __future__ import annotations

import os
from pathlib import Path
import queue
import re
import threading
import tkinter as tk
from tkinter import filedialog, messagebox, ttk


BG = "#19171c"
BANNER = "#261d25"
PANEL = "#221f25"
FIELD = "#131217"
INK = "#fbf3e7"
MUTED = "#cec2bf"
GOLD = "#edbe85"
OK = "#9ddcc7"
WARN = "#ffa896"
BORDER = "#50444b"
ACTIONS = {"install": "Установка", "verify": "Проверка", "remove": "Перенос мода в архив"}
COUNTER = re.compile(r"(?<!\d)(\d+)\s+из\s+(\d+)(?!\d)", re.IGNORECASE)


def display_text(message):
    """Keep local account names out of messages which may be screenshotted."""
    text = str(message).strip().replace("\0", "")
    for home in {os.environ.get("USERPROFILE"), os.environ.get("HOME")} - {None, ""}:
        # Match either slash convention, including quoted OS error paths.
        pieces = re.split(r"[\\/]+", home.strip("\\/"))
        if len(pieces) > 1:
            pattern = r"[\\/]+".join(re.escape(p) for p in pieces)
            text = re.sub(pattern + r"""(?=[\\/\s'"’»]|$)""", "[профиль]", text, flags=re.I)
    return re.sub(r"""(?i)\b[A-Z]:[\\/]+(?:Users|Пользователи)[\\/]+[^\\/'\r\n"»]+""",
                  "[профиль]", text)


def execute(api, events, action, game, cache):
    """This thread never accesses any Tk object, including Tk variables."""
    try:
        if action == "discover":
            events.put(("found", api.discover()))
            return

        def report(message):
            events.put(("status", display_text(message)))

        result = api.run(action, game, cache, report)
        events.put(("success", display_text(result)))
    except Exception as exc:
        if action == "discover":
            events.put(("found", None))
        else:
            events.put(("error", display_text(exc) or "Операция прервана. Попробуйте ещё раз."))


class Setup:
    def __init__(self, root, api):
        self.root, self.api = root, api
        self.events = queue.Queue()
        self.active = self.last_error = self.cache = None
        self.game = tk.StringVar(master=root)
        self.controls = []
        self.pending = None
        self.animating = False
        self.touched = False
        root.title("Kaurava V • Heart of the Hive")
        icon = Path(__file__).parent / "setup.ico"
        if os.name == "nt" and icon.is_file():
            try:
                root.iconbitmap(default=str(icon))
            except tk.TclError:
                pass  # The packaged executable carries its own fallback icon.
        root.configure(bg=BG)
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.resizable(True, False)
        # Work in logical pixels and scale controls, fonts and illustration together.
        width, height = root.winfo_screenwidth(), root.winfo_screenheight()
        self.scale = max(.72, min(root.winfo_fpixels("1i") / 96, (width - 30) / 710, (height - 110) / 586))
        px = self.px
        self.font = ("Segoe UI", -px(15))
        self.small = ("Segoe UI", -px(14))
        self.bold = (*self.font, "bold")
        self.header(api.VERSION)
        body = tk.Frame(root, bg=BG)
        body.pack(fill="x", padx=px(26), pady=(px(17), px(20)))
        body.grid_columnconfigure(0, weight=1)
        self.label(body, "Папка игры", self.bold).grid(row=0, column=0, sticky="w")
        self.found = self.label(body, "Поиск W40k.exe…", self.small, MUTED)
        self.found.grid(row=0, column=0, sticky="e")
        line = tk.Frame(body, bg=BG)
        line.grid(row=1, column=0, sticky="ew", pady=(px(6), px(14)))
        line.grid_columnconfigure(0, weight=1)
        self.entry = tk.Entry(line, textvariable=self.game, width=1, bg=FIELD, fg=INK,
                              font=self.font, relief="flat", bd=px(7), insertbackground=INK,
                              disabledbackground=FIELD, disabledforeground=MUTED,
                              highlightthickness=1, highlightbackground=BORDER, highlightcolor=GOLD)
        self.entry.grid(row=0, column=0, sticky="nsew", padx=(0, px(10)))
        self.controls.append(self.entry)
        self.game.trace_add("write", self.edited)
        self.button(line, "Обзор…", self.choose_game).grid(row=0, column=1, sticky="ns")
        self.label(body, "Компоненты", self.bold).grid(row=2, column=0, sticky="w")
        self.source = self.button(body, "Выбрать локальный кэш…", self.choose_cache, "text")
        self.source.grid(row=2, column=0, sticky="e")
        self.info = self.label(body, "", self.small, MUTED)
        self.info.configure(wraplength=px(646), height=3, anchor="nw")
        self.info.grid(row=3, column=0, sticky="ew", pady=(px(2), px(4)))
        self.source_text()

        actions = tk.Frame(body, bg=BG)
        actions.grid(row=4, column=0, sticky="ew")
        for idx, (name, title, mode, weight) in enumerate((
                ("install", "Установить", "primary", 5),
                ("verify", "Проверить", "normal", 3),
                ("remove", "Убрать мод…", "danger", 3))):
            actions.grid_columnconfigure(idx, weight=weight, uniform="action")
            button = self.button(actions, title, lambda op=name: self.start(op), mode)
            button.grid(row=0, column=idx, sticky="nsew", padx=(px(9) if idx else 0, 0))

        panel = tk.Frame(body, bg=PANEL, highlightthickness=1, highlightbackground=BORDER)
        panel.grid(row=5, column=0, sticky="ew", pady=(px(19), 0))
        panel.grid_columnconfigure(0, weight=1)
        self.heading = self.label(panel, "Установка и обновление", self.bold, GOLD)
        self.heading.grid(row=0, column=0, sticky="w", padx=px(15), pady=(px(12), px(8)))
        self.retry = self.button(panel, "Повторить", self.repeat, "text")
        self.retry.grid(row=0, column=0, sticky="e", padx=px(15), pady=(px(8), px(4)))
        self.retry.grid_remove()
        self.bar = tk.Canvas(panel, height=px(4), width=1, bd=0, bg=BORDER, highlightthickness=0)
        self.bar.grid(row=1, column=0, sticky="ew", padx=px(15))
        self.fraction, self.phase = 0, 0
        self.bar.bind("<Configure>", lambda event: self.paint())
        self.details = tk.Text(panel, height=4, width=1, wrap="word", bg=PANEL, fg=INK,
                               font=self.small, spacing3=px(2), borderwidth=0, highlightthickness=0,
                               cursor="arrow", takefocus=True, exportselection=False)
        self.details.grid(row=2, column=0, sticky="ew", padx=(px(15), px(9)), pady=px(11))
        scroll = ttk.Scrollbar(panel, orient="vertical", command=self.details.yview)
        scroll.grid(row=2, column=1, sticky="ns", pady=px(11), padx=(0, px(8)))

        def on_scroll(first, last):
            scroll.set(first, last)
            if float(first) <= 0 and float(last) >= 1:
                scroll.grid_remove()
            elif not scroll.winfo_manager():
                scroll.grid()

        self.details.configure(yscrollcommand=on_scroll)
        self.describe("Запустите игру один раз через Steam и закройте её. Распакуйте весь ZIP.\n"
                      "При обновлении с 0.16.0, 0.17.0–0.17.1, 0.18.0–0.18.8 или 0.19.0–0.19.7, 0.20.0, 0.20.4, 0.20.5, 0.21.0, 0.21.2 сохранится резервная копия. Кооператив пока недоступен.")
        root.update_idletasks()
        w, h = px(710), root.winfo_reqheight()
        root.minsize(w, h)
        root.geometry(f"{w}x{h}+{max(0,(width-w)//2)}+{max(0,(height-h-40)//2)}")
        self.launch("discover", None, None)
        self.pending = root.after(60, self.poll)

    def px(self, n):
        return max(1, round(n * self.scale))

    def label(self, host, text, font, fg=INK):
        return tk.Label(host, text=text, font=font, anchor="w", justify="left", fg=fg,
                        bg=host["bg"], bd=0, padx=0, pady=0)

    def button(self, host, title, action, mode="normal"):
        link = mode == "text"
        main = mode == "primary"
        px = self.px
        bg = host["bg"] if link else GOLD if main else "#362e36"
        fg = "#25181b" if main else GOLD if link else WARN if mode == "danger" else INK
        b = tk.Button(host, text=title, command=action, relief="flat", overrelief="flat",
                      bg=bg, fg=fg, bd=0, activebackground="#ffd8a1" if main else "#493b44",
                      activeforeground=fg, cursor="hand2", disabledforeground="#7e6a60" if main else "#a59498",
                      font=("Segoe UI", -px(18), "bold") if main else self.small if link else self.bold,
                      highlightthickness=1, highlightbackground=bg, highlightcolor=INK,
                      padx=px(3 if link else 17), pady=px(3 if link else 10 if main else 7))
        self.controls.append(b)
        return b

    def header(self, version):
        px = self.px
        c = tk.Canvas(self.root, width=1, height=px(100), bg=BANNER, bd=0, highlightthickness=0)
        c.pack(fill="x")
        c.create_text(px(26), px(35), text="Kaurava V • Heart of the Hive", anchor="w",
                      fill=INK, font=("Georgia", -px(30)))
        c.create_text(px(27), px(72), text=f"Soulstorm     /     Тираниды     /     Соло     /     {version}",
                      anchor="w", fill=GOLD, font=self.small)

        def orbit(event):
            c.delete("orbit")
            x, y = event.width - px(91), px(52)
            for radius, colour in ((89, "#47323a"), (72, "#633d45"), (55, "#885454"), (34, "#c98e69")):
                r = px(radius)
                c.create_oval(x-r, y-r, x+r, y+r, outline=colour, tags="orbit")
            for dx, dy, size, colour in ((-66, -28, 4, "#ad6860"), (49, 25, 4, "#db9869"),
                                          (-22, 26, 3, GOLD), (66, -28, 3, "#ad6860")):
                a, b, r = x + round(dx*self.scale), y + round(dy*self.scale), px(size)
                c.create_oval(a-r, b-r, a+r, b+r, fill=colour, outline=BANNER, tags="orbit")
            c.create_text(x, y, text="V", fill=GOLD, font=("Georgia", -px(34)), tags="orbit")
            c.create_line(0, event.height-1, event.width, event.height-1, fill="#7c5145", tags="orbit")
        c.bind("<Configure>", orbit)

    def edited(self, *_):
        self.touched = True
        self.found.configure(text="Dawn of War • Definitive Edition" if self.game.get().strip()
                             else "Выберите папку с W40k.exe", fg=MUTED)

    def choose_game(self):
        path = filedialog.askdirectory(parent=self.root, title="Папка игры с W40k.exe", mustexist=True)
        if path:
            self.game.set(str(Path(path)))
            self.entry.xview_moveto(1)

    def choose_cache(self):
        if self.cache is not None:
            self.cache = None
        else:
            path = filedialog.askdirectory(parent=self.root, title="Папка с файлами компонентов", mustexist=True)
            if not path:
                return
            self.cache = Path(path)
        self.source_text()

    def source_text(self):
        if self.cache is None:
            self.source.configure(text="Выбрать локальный кэш…")
            self.info.configure(text="Для чистой установки оставьте около 3 ГБ места. "
                                "Tyranid Mod 0.5b3, FreeUI 2.78 и распаковщик займут около 101 МБ при загрузке. "
                                "Целые установки 0.16.0, 0.17.0–0.17.1, 0.18.0–0.18.8 и 0.19.0–0.19.7, 0.20.0, 0.20.4, 0.20.5, 0.21.0, 0.21.2 обновляются без сети.")
        else:
            self.source.configure(text="Вернуться к загрузке из сети")
            name = self.cache.name or self.cache.anchor
            self.info.configure(text="Папка «" + (name if len(name) < 38 else "…" + name[-36:]) +
                                "». Установка без сети. В кэше должны быть файлы Tyranid Mod 0.5b3, FreeUI 2.78 и программы распаковки.")

    def describe(self, text):
        self.details.configure(state="normal")
        self.details.delete("1.0", "end")
        self.details.insert("1.0", text)
        self.details.configure(state="disabled")
        self.details.yview_moveto(0)

    def paint(self):
        self.bar.delete("all")
        w, h = self.bar.winfo_width(), self.bar.winfo_height()
        if self.animating:
            x = abs(self.phase - 30) / 30 * w * .74
            self.bar.create_rectangle(x, 0, x + .26*w, h, fill=GOLD, outline="")
        elif self.fraction:
            self.bar.create_rectangle(0, 0, self.fraction*w, h, fill=GOLD if self.active else OK, outline="")

    def launch(self, action, game, cache):
        # A non-daemon worker must finish before the process may exit.
        threading.Thread(target=execute, args=(self.api, self.events, action, game, cache),
                         name="K5-" + action, daemon=False).start()

    def repeat(self):
        if self.last_error:
            self.start(self.last_error)

    def start(self, action):
        if self.active:
            return
        path = self.game.get().strip().strip('"')
        if action == "install" and not path:
            self.heading.configure(text="Укажите папку игры", fg=WARN)
            self.describe("Нажмите «Обзор…» и выберите папку с W40k.exe. "
                          "Для проверки и удаления мода выбирать папку не нужно.")
            self.retry.grid_remove()
            return
        if action == "remove" and not messagebox.askyesno(
                "Убрать мод?", "Перенести папку KauravaNative в архив?\n\n"
                "Общие компоненты, профиль и сохранения останутся на месте.",
                parent=self.root, default=messagebox.NO, icon=messagebox.WARNING):
            return
        self.active = action
        self.last_error = None
        self.retry.grid_remove()
        for control in self.controls:
            control.configure(state="disabled", cursor="arrow")
        self.heading.configure(text=ACTIONS[action], fg=GOLD)
        self.describe("Подготовка файлов…")
        self.animating = True
        self.fraction = 0
        self.paint()
        self.launch(action, Path(path) if path else None, self.cache if action == "install" else None)

    def finish(self, success, message):
        action = self.active
        self.active = None
        self.animating = False
        self.fraction = 1 if success else 0
        self.paint()
        for control in self.controls:
            control.configure(state="normal", cursor="xterm" if control is self.entry else "hand2")
        if success:
            self.heading.configure(text={"install": "Мод установлен", "verify": "Проверка завершена",
                                         "remove": "Мод убран"}[action], fg=OK)
            if action == "install" and "Heart of the Hive" not in message:
                message += "\nЗапустите игру через Steam. В менеджере модов включите «Kaurava V - Heart of the Hive»."
        else:
            self.heading.configure(text=ACTIONS[action] + " · Ошибка", fg=WARN)
            self.last_error = action
            self.retry.grid()
        self.describe(message.strip())

    def poll(self):
        latest = None
        for _ in range(500):
            try:
                kind, message = self.events.get_nowait()
            except queue.Empty:
                break
            if kind == "found":
                if not self.touched:
                    if message:
                        self.game.set(str(message))
                        self.entry.xview_moveto(1)
                        self.found.configure(text="Папка найдена автоматически", fg=OK)
                    else:
                        self.found.configure(text="Выберите папку с W40k.exe", fg=MUTED)
            elif kind == "status":
                latest = message
            else:
                latest = None
                self.finish(kind == "success", message)
        if latest and self.active:
            self.describe(latest)
            count = COUNTER.search(latest)
            self.animating = not count or not int(count[2])
            if not self.animating:
                self.fraction = min(1, int(count[1]) / int(count[2]))
                self.paint()
        if self.animating:
            self.phase = (self.phase + 1) % 60
            self.paint()
        self.pending = self.root.after(40 if self.active else 150, self.poll)

    def close(self):
        if self.active:
            self.heading.configure(text=ACTIONS[self.active] + " · Дождитесь завершения", fg=GOLD)
            return
        if self.pending is not None:
            self.root.after_cancel(self.pending)
        self.root.destroy()


def main(api):
    if os.name == "nt":
        import ctypes
        ctypes.windll.user32.SetProcessDPIAware()
    root = tk.Tk()
    root.withdraw()
    Setup(root, api)
    root.deiconify()
    root.mainloop()
