"""Windows desktop interface. Background workers never call Tk directly."""

import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from . import __version__
from .effects import GROUND, MAPS, WEATHER
from .session import discover, normalize_game, run

BG, PANEL, TILE, BORDER = "#10161e", "#18212c", "#202c39", "#344358"
TEXT, MUTED, MINT, ACTIVE = "#eff5fa", "#a7b8ca", "#65edd0", "#173e3e"
FONT = "Microsoft YaHei UI"


def mark(canvas, x, y, weather, color):
    """Small line icons for the precipitation tiles."""

    def line(*xy):
        canvas.create_line(*xy, fill=color, width=2, capstyle=tk.ROUND)

    if weather == "default":
        canvas.create_oval(x - 5, y - 5, x + 5, y + 5, outline=color, width=2)
        for a, b in ((1, 0), (0, 1), (-1, 0), (0, -1)):
            line(x + 9 * a, y + 9 * b, x + 12 * a, y + 12 * b)
        return
    if weather in ("snow", "blizzard"):
        for a, b in ((0, 11), (10, 6), (-10, 6)):
            line(x - a, y - b, x + a, y + b)
        if weather == "blizzard":
            line(x - 13, y - 7, x - 7, y - 7)
            line(x + 8, y + 9, x + 14, y + 9)
        return
    canvas.create_line(
        x - 9,
        y + 1,
        x - 15,
        y - 6,
        x - 7,
        y - 8,
        x - 3,
        y - 15,
        x + 6,
        y - 12,
        x + 7,
        y - 8,
        x + 14,
        y - 7,
        x + 11,
        y + 1,
        x + 6,
        y + 1,
        smooth=True,
        width=2,
        fill=color,
    )
    if weather in ("night_storm", "thunderstorm", "thundersnow"):
        line(x + 1, y - 3, x - 3, y + 4, x + 2, y + 4, x - 1, y + 11)
    else:
        line(x + 1, y + 3, x - 1, y + 8)
    for dx in (-8, 8):
        length = 7 if weather in ("downpour", "thunderstorm") else 4
        if weather in ("sleet", "thundersnow") and dx > 0:
            line(x + dx - 2, y + 7, x + dx + 2, y + 7)
            line(x + dx, y + 5, x + dx, y + 9)
        else:
            line(x + dx, y + 4, x + dx - 2, y + 4 + length)


class Window:
    def __init__(self, root, scan=True):
        self.root = root
        root.title("MapFX  ·  CS2 地图特效")
        root.configure(bg=BG)
        root.option_add("*Font", (FONT, 10))
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.events = queue.Queue()
        self.busy = False
        self.paths = {"game": "", "pack": "", "demo": ""}
        self.manual = set()
        self.labels = {}
        self.buttons = []
        self.values = ["de_dust2", "snow", "default"]
        self.tiles = []
        self.status = tk.StringVar(value="正在查找本机资源…" if scan else "请选择资源包")
        body = tk.Frame(root, bg=BG)
        body.pack(fill="both", expand=True, padx=26, pady=12)
        top = tk.Frame(body, bg=BG)
        top.pack(fill="x")
        logo = tk.Canvas(top, width=38, height=38, bg=BG, highlightthickness=0)
        logo.pack(side="left", padx=(0, 10))
        for i, c in enumerate((MINT, "#3dbba6", "#2b776e")):
            y = 4 + i * 8
            logo.create_polygon(
                2, y + 7, 18, y, 35, y + 7, 35, y + 11, 18, y + 4, 2, y + 11, fill=c
            )
        self.label(top, "MapFX", 18, TEXT, True).pack(side="left")
        self.label(top, "  /  CS2 地图特效", 11).pack(side="left")
        self.label(top, f"v{__version__}   ·   离线预览版", 9, MINT).pack(side="right")
        area = tk.Frame(body, bg=PANEL, padx=14, pady=8)
        area.pack(fill="x", pady=(13, 0))
        for key, label in (("game", "CS2 目录"), ("pack", "效果资源包"), ("demo", "Demo 回放")):
            row = tk.Frame(area, bg=PANEL)
            row.pack(fill="x", pady=2)
            self.label(row, label, 10, TEXT, width=11).pack(side="left")
            self.button(row, "选择…", lambda k=key: self.pick(k), small=True).pack(side="right")
            if key == "demo":
                self.button(row, "清空", lambda: self.set_path("demo", None), small=True).pack(
                    side="right", padx=4
                )
            self.labels[key] = self.label(row, "", 9)
            self.labels[key].pack(side="left", fill="x", expand=True, padx=5)
            self.set_path(key, None)
        self.group(body, 0, "地图", MAPS, 7)
        self.group(body, 1, "天气", WEATHER, 3)
        self.group(body, 2, "地面材质", GROUND, 3)
        foot = tk.Frame(body, bg=BG)
        foot.pack(fill="x", pady=(15, 0))
        self.button(foot, "离线启动  ↗", self.preview).pack(side="right")
        self.button(foot, "导出到文件夹", self.export, primary=True).pack(side="right", padx=8)
        self.button(foot, "重新检测", self.rescan).pack(side="left")
        self.summary = self.label(foot, "", 9, TEXT)
        self.summary.pack(side="left", padx=11)
        self.refresh()
        self.bar = ttk.Progressbar(body, mode="indeterminate")
        self.bar.pack(fill="x", pady=(12, 6))
        self.line = self.label(body, "", 9, MUTED)
        self.line.configure(textvariable=self.status, wraplength=710)
        self.line.pack(fill="x")
        root.update_idletasks()
        width = max(776, root.winfo_reqwidth())
        height = root.winfo_reqheight()
        root.minsize(width, height)
        root.geometry(f"{width}x{height}")
        root.resizable(True, False)
        root.after(80, self.drain)
        if scan:
            self.scan()

    @staticmethod
    def label(parent, text, size, color=MUTED, bold=False, **kw):
        return tk.Label(
            parent,
            text=text,
            anchor="w",
            bg=parent["bg"],
            fg=color,
            font=(FONT, size, "bold" if bold else "normal"),
            **kw,
        )

    def button(self, parent, text, action, small=False, primary=False):
        btn = tk.Button(
            parent,
            text=text,
            command=action,
            bg=MINT if primary else TILE,
            activebackground="#99f4df" if primary else BORDER,
            fg=BG if primary else TEXT,
            activeforeground=BG if primary else TEXT,
            disabledforeground="#748495",
            relief="flat",
            bd=0,
            font=(FONT, 9 if small else 10, "bold" if primary else "normal"),
            cursor="hand2",
            padx=10 if small else 16,
            pady=3 if small else 9,
        )
        self.buttons.append(btn)
        return btn

    def group(self, parent, index, title, choices, cols):
        self.label(parent, title, 10, TEXT, True).pack(fill="x", pady=(9, 3))
        grid = tk.Frame(parent, bg=BG)
        grid.pack(fill="x")
        for col in range(cols):
            grid.columnconfigure(col, weight=1, uniform="col")
        for i, (key, value) in enumerate(choices.items()):
            tile = tk.Canvas(
                grid,
                bg=PANEL,
                width=1,
                height=43 if index == 1 else 34,
                cursor="hand2",
                highlightthickness=1,
                takefocus=True,
                highlightcolor=MINT,
            )
            tile.grid(
                row=i // cols,
                column=i % cols,
                sticky="ew",
                padx=(0, 6 if (i + 1) % cols else 0),
                pady=3,
            )
            spec = (tile, index, key, value)
            self.tiles.append(spec)
            for event in ("<Button-1>", "<space>", "<Return>"):
                tile.bind(event, lambda _, g=index, k=key: self.choose(g, k))
            tile.bind("<Configure>", lambda _, s=spec: self.paint(*s))

    def paint(self, tile, index, key, value):
        tile.delete("all")
        selected = self.values[index] == key
        tile.configure(
            bg=ACTIVE if selected else PANEL, highlightbackground=MINT if selected else BORDER
        )
        w, h = tile.winfo_width(), tile.winfo_height()
        color = MINT if selected else TEXT
        if index == 1:
            mark(tile, 28, h // 2, key, MINT if selected else MUTED)
        tile.create_text(
            56 if index == 1 else w // 2,
            h // 2,
            text=value,
            fill=color,
            anchor="w" if index == 1 else "center",
            font=(FONT, 10, "bold" if selected else "normal"),
        )
        if selected and index == 1:
            tile.create_text(w - 20, h // 2, text="✓", fill=MINT, font=("Segoe UI Symbol", 12))

    def choose(self, index, key):
        if not self.busy:
            self.values[index] = key
            self.refresh()

    def refresh(self):
        for spec in self.tiles:
            self.paint(*spec)
        text = "  ·  ".join(options[v] for v, options in zip(self.values, (MAPS, WEATHER, GROUND)))
        self.summary.configure(text=text)

    def set_path(self, key, path):
        self.paths[key] = str(path or "")
        value = (
            self.paths[key]
            or {
                "game": "请选择 CS2 安装目录",
                "pack": "请选择 map_visual_effects.vpk 或工坊分卷索引",
                "demo": "可选，留空时启动所选地图",
            }[key]
        )
        if len(value) > 60:
            value = "…" + value[-58:]
        self.labels[key].configure(text=value, fg=TEXT if path else MUTED)

    def pick(self, key):
        if key == "game":
            path = filedialog.askdirectory(title="选择 CS2 安装目录")
            if path:
                try:
                    path = normalize_game(Path(path))
                except (ValueError, OSError) as exc:
                    messagebox.showerror("CS2 目录", str(exc))
                    return
        else:
            path = filedialog.askopenfilename(
                filetypes=[("Valve Package", "*.vpk")] if key == "pack" else [("CS2 Demo", "*.dem")]
            )
        if path:
            self.manual.add(key)
            self.set_path(key, path)
            self.ready()

    def ready(self):
        if self.paths["game"] and self.paths["pack"]:
            self.status.set("导出仅生成本地文件。离线启动为实验功能，请先退出 CS2。")
        else:
            self.status.set("请补齐 CS2 目录和效果资源包。")

    def rescan(self):
        self.manual.clear()
        self.scan()

    def scan(self):
        self.status.set("正在检测 Steam 库和工坊目录…")
        self.start(discover, "found")

    def export(self):
        path = filedialog.askdirectory(title="选择输出位置，将自动新建独立文件夹")
        if path:
            self.start_job(Path(path))

    def preview(self):
        if messagebox.askokcancel(
            "实验性离线预览",
            "将以 -insecure 和 -worldwide 启动本地 CS2。\n"
            "请退出对战平台，不要加入在线服务器。\n游戏版本可能忽略临时搜索路径。\n\n要继续吗？",
        ):
            self.start_job(None)

    def start_job(self, path):
        values = self.values.copy()
        paths = self.paths.copy()
        self.start(
            lambda: run(
                paths["game"],
                paths["pack"],
                *values,
                lambda s: self.events.put(("progress", s)),
                export_to=path,
                demo=paths["demo"],
            ),
            "done",
        )

    def start(self, job, kind):
        if self.busy:
            return
        self.busy = True
        self.bar.start(12)
        for btn in self.buttons:
            btn.configure(state="disabled")

        def worker():
            try:
                self.events.put((kind, job()))
            except Exception as exc:
                self.events.put(("error", str(exc) or type(exc).__name__))

        threading.Thread(target=worker, daemon=False).start()

    def drain(self):
        while not self.events.empty():
            kind, result = self.events.get_nowait()
            if kind == "progress":
                self.status.set(result)
                continue
            self.busy = False
            self.bar.stop()
            for btn in self.buttons:
                btn.configure(state="normal")
            if kind == "found":
                for key, path in zip(("game", "pack"), result):
                    if path and key not in self.manual:
                        self.set_path(key, path)
                self.ready()
            elif kind == "done":
                self.status.set(result.splitlines()[0])
                messagebox.showinfo("MapFX", result)
            else:
                self.status.set("操作未完成，请检查文件和游戏版本。")
                messagebox.showerror("MapFX", result)
        self.root.after(80, self.drain)

    def close(self):
        if self.busy:
            self.status.set("请等待任务完成。如果正在预览，请先退出 CS2。")
        else:
            self.root.destroy()
