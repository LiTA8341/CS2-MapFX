"""Windows desktop interface. Background workers never call Tk directly."""

import queue
import struct
import threading
import tkinter as tk
from dataclasses import replace
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from . import __version__
from .archive import WEATHER_PACK, pack_size
from .effects import GROUND, MAPS, WEATHER
from .preview import Preview, sand_style
from .scene import LEVEL, LIGHT, SURFACE, decode
from .session import discover, normalize_game, run

BG, PANEL, TILE, BORDER = "#10161e", "#18212c", "#202c39", "#344358"
TEXT, MUTED, MINT, ACTIVE = "#eff5fa", "#a7b8ca", "#65edd0", "#173e3e"
FONT = "Microsoft YaHei UI"


FIELDS = (
    ("light", "环境", LIGHT),
    ("surface", "地表", SURFACE),
    ("finish", "反光", GROUND),
    ("rain", "降雨", LEVEL),
    ("snow", "降雪", LEVEL),
    ("bolt", "闪电", LEVEL),
)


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
        self.known = False
        self.extended = True  # A standalone illustration does not require a pack.
        self.preset = tk.StringVar()
        self.mode = tk.StringVar(value="未选择资源包")
        self.status = tk.StringVar(value="正在查找本机资源…" if scan else "请选择资源包")
        outer = tk.Frame(root, bg=BG)
        outer.pack(fill="both", expand=True, padx=18, pady=10)
        foot = tk.Frame(outer, bg=BG)
        foot.pack(side="bottom", fill="x", pady=(10, 0))
        self.launch = self.button(foot, "离线启动", self.preview)
        self.launch.pack(side="right")
        self.save = self.button(foot, "导出到文件夹", self.export, primary=True)
        self.save.pack(side="right", padx=8)
        self.button(foot, "重新检测", self.rescan, small=True).pack(side="left")
        self.line = self.label(foot, "", 9, MUTED)
        self.line.configure(textvariable=self.status, wraplength=285)
        self.line.pack(side="left", padx=10)
        self.bar = ttk.Progressbar(outer, mode="indeterminate", length=1)
        self.bar.pack(side="bottom", fill="x", pady=(6, 0))
        viewport = tk.Canvas(outer, bg=BG, width=1, height=1, highlightthickness=0)
        scroll = ttk.Scrollbar(outer, command=viewport.yview)
        scroll.pack(side="right", fill="y")
        viewport.configure(yscrollcommand=scroll.set)
        viewport.pack(side="left", expand=True, fill="both")
        body = tk.Frame(viewport, bg=BG)
        interior = viewport.create_window((0, 0), anchor="nw", window=body)
        body.bind("<Configure>", lambda e: viewport.configure(scrollregion=viewport.bbox("all")))
        viewport.bind("<Configure>", lambda e: viewport.itemconfigure(interior, width=e.width))

        def wheel(e):
            if body.winfo_height() > viewport.winfo_height():
                viewport.yview_scroll(-1 if e.delta > 0 else 1, "units")

        root.bind("<MouseWheel>", wheel)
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
        maps = tk.Frame(body, bg=BG)
        maps.pack(fill="x", pady=(10, 7))
        self.group(maps, "map", MAPS)
        editor = tk.Frame(body, bg=BG)
        editor.pack(fill="x")
        visual = tk.Frame(editor, bg=PANEL, padx=10, pady=9)
        toolbar = tk.Frame(visual, bg=PANEL)
        toolbar.pack(fill="x", pady=(0, 7))
        self.pause = self.button(toolbar, "暂停", self.toggle, small=True)
        self.pause.pack(side="right")
        self.caption = self.label(toolbar, "", 10, TEXT, True)
        self.caption.pack(side="left")
        self.canvas = Preview(visual)
        self.canvas.pack(fill="both", expand=True)
        self.summary = self.label(visual, "", 9)
        self.summary.pack(fill="x", pady=(6, 0))
        controls = tk.Frame(editor, bg=PANEL, padx=10, pady=9)
        bar = tk.Frame(controls, bg=PANEL)
        bar.pack(fill="x", pady=(0, 5))
        self.label(bar, "场景效果", 10, TEXT, True).pack(side="left")
        self.button(bar, "重置", self.reset, small=True).pack(side="right")
        menu = tk.Menubutton(
            bar,
            textvariable=self.preset,
            bg=TILE,
            fg=MINT,
            activebackground=ACTIVE,
            activeforeground=MINT,
            padx=9,
            pady=3,
            cursor="hand2",
            font=(FONT, 9),
        )
        choices = tk.Menu(
            menu, tearoff=False, bg=TILE, fg=TEXT, activebackground=ACTIVE, activeforeground=MINT
        )
        for key, title in WEATHER.items():
            choices.add_command(label=title, command=lambda k=key: self.choose("preset", k))
        menu.configure(menu=choices)
        menu.pack(side="right", padx=6)
        self.buttons.append(menu)
        for field, title, options in FIELDS:
            row = tk.Frame(controls, bg=PANEL)
            row.pack(fill="x", pady=2)
            self.label(row, title, 10, width=5).pack(side="left")
            group = tk.Frame(row, bg=PANEL)
            group.pack(side="left", fill="x", expand=True)
            self.group(group, field, options)
        self.shadows = tk.BooleanVar(value=False)
        self.shadow_toggle = tk.Checkbutton(
            controls,
            text="动态投影",
            variable=self.shadows,
            command=lambda: self.choose("dynamic_shadows", self.shadows.get()),
            font=(FONT, 10),
            bg=PANEL,
            fg=TEXT,
            selectcolor=ACTIVE,
            activebackground=PANEL,
            activeforeground=MINT,
            disabledforeground=MUTED,
            highlightthickness=0,
            cursor="hand2",
        )
        self.buttons.append(self.shadow_toggle)
        self.hint = self.label(controls, "", 9, MINT)
        self.hint.configure(textvariable=self.mode)
        self.hint.pack(fill="x", pady=(6, 0))

        self.compact = None

        def layout(width):
            compact = width < max(850, int(root.winfo_fpixels("1i") * 8.45))
            self.summary.configure(wraplength=max(180, (width if compact else width // 2) - 38))
            self.hint.configure(wraplength=max(180, (width if compact else width // 2) - 38))
            self.line.configure(wraplength=max(120, width - 470))
            if compact == self.compact:
                return
            self.compact = compact
            controls.grid_forget()
            visual.grid_forget()
            editor.columnconfigure(0, weight=1, uniform="half")
            editor.columnconfigure(1, weight=0 if compact else 1, uniform="" if compact else "half")
            visual.grid(row=0, column=0, sticky="nsew")
            controls.grid(
                row=int(compact),
                column=int(not compact),
                sticky="nsew",
                padx=(0 if compact else 10, 0),
                pady=(8 if compact else 0, 0),
            )
            self.canvas.configure(height=155 if compact else 205)
            for i, (tile, field, *_) in enumerate(self.tiles[: len(MAPS)]):
                cols = 4 if compact else 7
                tile.grid_configure(row=i // cols, column=i % cols)
            for col in range(7):
                maps.columnconfigure(
                    col,
                    weight=1 if not compact or col < 4 else 0,
                    uniform="col" if not compact or col < 4 else "",
                )

        self.layout = layout
        body.bind("<Configure>", lambda event: layout(event.width), add="+")
        self.refresh()
        scale = max(1, root.winfo_fpixels("1i") / 96)
        root.minsize(620, 440)
        root.geometry(
            f"{min(int(990 * scale), root.winfo_screenwidth() - 32)}x{min(int(665 * scale), root.winfo_screenheight() - 85)}"
        )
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

    def group(self, parent, field, options):
        for col, (key, value) in enumerate(options.items()):
            parent.columnconfigure(col, weight=1, uniform="col")
            tile = tk.Button(
                parent,
                text=value,
                command=lambda k=key: self.choose(field, k),
                width=1,
                bd=0,
                relief="flat",
                pady=6,
                font=(FONT, 10),
                highlightthickness=1,
                activeforeground=MINT,
                activebackground=ACTIVE,
                highlightcolor=MINT,
                cursor="hand2",
                disabledforeground=MUTED,
            )
            tile.grid(row=0, column=col, sticky="ew", padx=2, pady=1)
            tile.bind("<Return>", lambda _, b=tile: b.invoke())
            self.tiles.append((tile, field, key))
            self.buttons.append(tile)

    def reset(self):
        if not self.busy:
            self.values[1:] = ["default", "default"]
            self.refresh()

    def toggle(self):
        self.canvas.toggle()
        self.pause.configure(text="继续" if self.canvas.paused else "暂停")

    def locked(self, scene, field, key):
        if self.busy:
            return True
        if field == "dynamic_shadows":
            return not self.extended or scene.light != "night_storm"
        if not self.extended and (field, key) in (("light", "sand"), ("surface", "soaked")):
            return True
        return scene.light == "sand" and field in ("surface", "rain", "snow", "bolt")

    def choose(self, field, key):
        scene = decode(self.values[1])
        if self.locked(scene, field, key):
            return
        if field == "map":
            self.values[0] = key
        elif field == "preset":
            self.values[1] = key
        elif field == "finish":
            self.values[2] = key
        else:
            patch = {field: key}
            if field == "light" and key != "night_storm":
                patch["dynamic_shadows"] = False
            if field == "light" and key == "sand":
                patch.update(surface="dry", rain=0, snow=0, bolt=0)
            self.values[1] = replace(scene, **patch).encode()
        self.refresh()

    def refresh(self):
        name, weather, finish = self.values
        scene = decode(weather)
        selected = {**vars(scene), "map": name, "finish": finish}
        for button, field, key in self.tiles:
            on = selected[field] == key
            button.configure(
                state="disabled" if self.locked(scene, field, key) else "normal",
                bg=ACTIVE if on else TILE,
                fg=MINT if on else TEXT,
                highlightbackground=MINT if on else TILE,
            )
        self.shadows.set(scene.dynamic_shadows)
        if scene.light == "night_storm":
            if not self.shadow_toggle.winfo_manager():
                self.shadow_toggle.pack(before=self.hint, anchor="w", padx=2, pady=(4, 0))
            self.shadow_toggle.configure(
                state="disabled" if self.locked(scene, "dynamic_shadows", True) else "normal"
            )
        else:
            self.shadow_toggle.pack_forget()
        self.preset.set(WEATHER.get(weather, "自由组合") + "  ▾")
        self.caption.configure(text=MAPS[name] + "   /   动态示意")
        light = sand_style(name) if scene.light == "sand" else LIGHT[scene.light]
        surface = SURFACE[scene.surface]
        if name == "de_ancient" and scene.surface == "soaked":
            surface = "全景湿润（本图沿用湿地）"
        summary = [light, surface, GROUND[finish]]
        if scene.dynamic_shadows:
            summary.append("动态投影")
        summary.extend(
            label + LEVEL[level]
            for label, level in [("雨", scene.rain), ("雪", scene.snow), ("闪电", scene.bolt)]
            if level
        )
        self.summary.configure(text=" · ".join(summary))
        self.canvas.set(name, scene, list(GROUND).index(finish))
        requires_new = scene.light == "sand" or scene.surface == "soaked" or scene.dynamic_shadows
        incompatible = requires_new and not self.extended
        if not self.paths["pack"]:
            self.mode.set("当前仅显示示意图，导出或启动前请选择资源包")
        elif not self.known:
            self.mode.set("资源包不匹配，请更新工坊资源包或重新选择")
        elif incompatible:
            self.mode.set("所选效果需 mapfx.5，请更新资源包或切回原有效果")
        elif not self.extended:
            self.mode.set("旧版包仅支持原有效果。新增选项需 mapfx.5")
        elif weather == "default" and finish == "default":
            self.mode.set("请选择至少一项效果，再导出或离线启动")
        else:
            self.mode.set("已识别 mapfx.5，导出或启动时校验完整性")
        self.hint.configure(fg=MINT if self.known and self.extended else "#f4bd79")
        enabled = (
            self.known
            and not incompatible
            and self.paths["game"]
            and self.paths["pack"]
            and (weather != "default" or finish != "default")
            and not self.busy
        )
        for btn in (self.save, self.launch):
            btn.configure(state="normal" if enabled else "disabled")

    def set_path(self, key, path):
        self.paths[key] = str(path or "")
        if key == "pack":
            self.known = False
            self.extended = not path
            if path:
                try:
                    self.extended = pack_size(Path(path)) == WEATHER_PACK[0]
                    self.known = True
                except (OSError, ValueError, struct.error):
                    pass
        if hasattr(self, "canvas"):
            self.refresh()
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
            self.status.set("导出仅生成本地文件。离线启动为实验功能。")
        else:
            self.status.set("请补齐 CS2 目录和效果资源包。")

    def rescan(self):
        self.manual.difference_update(("game", "pack"))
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
            self.refresh()
            if kind == "found":
                for key, path in zip(("game", "pack"), result):
                    if key not in self.manual:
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
