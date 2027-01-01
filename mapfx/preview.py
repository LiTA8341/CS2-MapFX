"""An illustrative skyline, drawn entirely with Tk primitives. No game assets."""

import math
import random
import time
import tkinter as tk

# Zenith, horizon, architecture, accent, paving
PALETTES = {
    "day": ("#448ec4", "#ffdfaf", "#b78563", "#ffe6b5", "#b2967d"),
    "rain": ("#364e69", "#bbced6", "#687d91", "#d9fbff", "#667283"),
    "snow": ("#739abc", "#f0fcff", "#8294aa", "#f6f1ce", "#96a2ae"),
    "night_storm": ("#101631", "#635d90", "#302e50", "#ffc074", "#262745"),
    "sand": ("#906443", "#f3ca88", "#bd8754", "#ffeab9", "#ad8560"),
}
# One lighting option with a local palette for each environment.
SAND_STYLES = {
    "de_inferno": ("陶土色扬尘", ("#726059", "#dfbeaa", "#ac6f59", "#ffdab4", "#8a7470")),
    "de_ancient": ("白雾", ("#8498a0", "#e7eeee", "#83988d", "#f5ffff", "#758884")),
    "de_nuke": ("青灰薄雾", ("#475e6a", "#afc6c5", "#5b7987", "#d5e9e4", "#536976")),
    "de_cache": ("青灰薄雾", ("#476367", "#95c5c2", "#687e79", "#cee5df", "#536768")),
}


def sand_style(name):
    return SAND_STYLES[name][0] if name in SAND_STYLES else "橘黄扬沙"


def palette(name, light):
    if light == "sand" and name in SAND_STYLES:
        return SAND_STYLES[name][1]
    return PALETTES[light]


def blend(a, b, t):
    return "#" + "".join(
        f"{round(int(a[i : i + 2], 16) * (1 - t) + int(b[i : i + 2], 16) * t):02x}"
        for i in (1, 3, 5)
    )


class Preview(tk.Canvas):
    def __init__(self, parent):
        super().__init__(parent, width=1, height=200, bg="#162538", highlightthickness=0)
        self.paused = False
        self.current = None
        self.clock = 0
        self.last = time.perf_counter()
        self.timer = None
        rng = random.Random(47)
        self.dots = [(rng.random(), rng.random(), rng.random()) for _ in range(160)]
        self.bind("<Configure>", lambda _: self.render())
        self.bind("<Map>", lambda _: self.render())
        self.bind("<Unmap>", lambda _: self.stop())

    def stop(self):
        if self.timer:
            self.after_cancel(self.timer)
            self.timer = None

    def toggle(self):
        self.paused = not self.paused
        self.render()

    def set(self, name, scene, finish):
        selection = (name, scene, finish)
        if selection != self.current:
            self.current = selection
            self.render()

    def render(self):
        self.stop()
        w, h = self.winfo_width(), self.winfo_height()
        if not self.current or min(w, h) < 10:
            return
        self.delete("all")
        name, scene, finish = self.current
        rng = random.Random(name)
        top, sky, wall, gold, road = palette(name, scene.light)
        dark = blend(wall, "#0b1728", 0.47)
        y = h * 0.67
        wet = scene.surface in ("wet", "soaked")
        soaked = scene.surface == "soaked" and name != "de_ancient"
        ice = scene.surface == "snow"
        if ice:
            road = blend("#effaff", sky, 0.25 if scene.light != "night_storm" else 0.67)
        elif wet:
            road = blend(road, "#132238", 0.68 if soaked else 0.55)

        def box(x, y, u, v, c):
            self.create_rectangle(x, y, u, v, fill=c, outline="")

        def line(*points, c, n=1):
            self.create_line(*points, fill=c, width=n)

        for i in range(44):
            box(0, y * i / 44, w, y * (i + 1) / 44 + 1, blend(top, sky, i / 43))
        night = scene.light == "night_storm"
        if night:
            for x, z, r in self.dots[:28]:
                box(x * w, z * h * 0.29, x * w + 1 + r, z * h * 0.29 + 1 + r, "#bdc6ec")
        if scene.light not in ("rain", "sand"):
            x, z = w * 0.61, h * 0.214
            for r, t in ((0.127, 0.11), (0.096, 0.18), (0.062, 0.95)):
                d = h * r
                self.create_oval(
                    x - d,
                    z - d,
                    x + d,
                    z + d,
                    outline="",
                    fill=blend(blend(top, sky, 0.32), "#fff6db", t),
                )
        for j in range(2):
            for i in range(19):
                x = w * i / 18
                box(
                    x,
                    y - h * rng.uniform(0.06, 0.28 - j * 0.05),
                    x + w / 16,
                    y,
                    blend(sky, wall, 0.38 + 0.31 * j),
                )
        for i in range(24):
            box(
                0,
                y + (h - y) * i / 24,
                w,
                y + (h - y) * (i + 1) / 24 + 1,
                blend(road, sky, 0.28 * (1 - i / 24)),
            )
        # Converging paving joints, then reflected streaks beneath the windows.
        joint = blend(road, dark, 0.19)
        for i in range(-5, 7):
            line(w * 0.51, y, w * (0.5 + i * 0.19), h, c=joint)
        for i in range(1, 6):
            z = y + (h - y) * (i / 6) ** 2
            line(0, z, w, z, c=joint)
        gloss = (0, 0.48, 0.83)[finish]
        if soaked:
            # Broad reflections broken by the paving joints. Keep building positions
            # independent of the number of highlights drawn on the road.
            ripples = random.Random(name + "-surface")
            for center in (0.27, 0.40, 0.59, 0.75):
                tint = gold if night else sky
                for i in range(30):
                    scale = i / 30
                    x = w * (center + (center - 0.5) * scale * 0.55)
                    z = y + scale * (h - y)
                    width = w * ripples.uniform(0.012, 0.052) * (1 + scale)
                    color = blend(road, tint, (0.41 - 0.25 * scale) * (1 + gloss * 0.4))
                    line(x - width, z, x + width, z, c=color, n=2)
        if wet or finish:
            for _ in range(86):
                x = rng.random() * w
                z = rng.random() ** 1.5
                width = rng.uniform(0.004, 0.054) * w
                tint = gold if int(x / w * 10) % 3 == 0 else sky
                color = blend(road, tint, (0.27 if wet else 0.06) + gloss * 0.49 * (1 - z))
                line(x, y + z * (h - y), x + width, y + z * (h - y), c=color, n=1 + int(gloss * 2))
        for side in (0, 1):
            for j in range(3):
                size = w * (0.21 - j * 0.042)
                x = (2 - j) * w * 0.112 if not side else w - (2 - j) * w * 0.112 - size
                z = h * (0.42 - j * 0.08 + rng.uniform(-0.065, 0.055))
                bottom = y + j * h * 0.047
                tone = blend(wall, dark, 0.2 * j)
                box(x, z, x + size, bottom, tone)
                box(x, z, x + size * 0.18, bottom, dark)
                box(x - 2, z - 4, x + size + 2, z + 2, "#ecf6ff" if ice else dark)
                box(x + size * 0.3, bottom - h * 0.14, x + size * 0.78, bottom, dark)
                for col in (0.3, 0.63):
                    for row in range(2):
                        a = x + size * col
                        b = z + h * (0.045 + 0.087 * row)
                        if b + 12 < bottom - h * 0.15:
                            box(
                                a,
                                b,
                                a + 0.17 * size,
                                b + h * 0.049,
                                gold if night and rng.random() > 0.4 else dark,
                            )
                            box(
                                a - 2,
                                b + h * 0.049,
                                a + 0.17 * size + 2,
                                b + h * 0.049 + 2,
                                sky if ice else wall,
                            )
                if j == 1:
                    box(x + size * 0.3, z - h * 0.07, x + size * 0.7, z - 3, dark)
                if j == 2:
                    line(x + size * 0.5, z, x + size * 0.5, z - h * 0.115, c=dark, n=2)
        for i in (0, 7):
            self.create_line(
                w * 0.05,
                h * 0.23 + i,
                w * 0.51,
                h * 0.44 + i,
                w * 0.95,
                h * 0.24 + i,
                fill=dark,
                smooth=True,
            )
        self.last = time.perf_counter()
        self.tick()

    def tick(self):
        self.timer = None
        now = time.perf_counter()
        if not self.paused:
            self.clock += min(0.09, now - self.last)
        self.last = now
        t = self.clock
        name, scene, _ = self.current
        w, h = self.winfo_width(), self.winfo_height()
        self.delete("weather")
        if scene.light == "sand":
            _, horizon, wall, accent, _ = palette(name, scene.light)
            tint = blend(wall, accent, 0.56)
            for x, y, r in self.dots[:54]:
                # Different speeds and offsets prevent parallel rows of grains.
                phase = 2 * math.pi * y
                a = (x + t * (0.074 + 0.12 * r) + 0.018 * math.sin(t + phase)) % 1 * w
                b = (0.16 + y * 0.75 + 0.024 * math.sin(t * 1.4 + x * 11)) * h
                self.create_line(
                    a,
                    b,
                    a + 1 + 2 * r,
                    b - 0.5,
                    fill=tint if r < 0.65 else horizon,
                    tags="weather",
                )
        # No full-frame flashes. The bolt fades against the sky.
        if scene.bolt:
            period = 5.2 if scene.bolt == 1 else 3.3
            phase = t % period
            if phase < 1.1 or self.paused:
                tint = blend(
                    PALETTES[scene.light][0], "#fafbff", 1 if self.paused else 1 - phase / 1.1
                )
                for offset in range(scene.bolt):
                    x = w * (0.36 + offset * 0.32)
                    self.create_line(
                        x,
                        0,
                        x - 20,
                        h * 0.15,
                        x - 7,
                        h * 0.13,
                        x - 36,
                        h * 0.34,
                        fill=tint,
                        width=2,
                        tags="weather",
                    )
        for x, y, r in self.dots[: scene.rain * 74]:
            f = (y + t * (0.9 + r * 0.75)) % 1
            a, b = (x - 0.09 * f) % 1 * w, f * h
            if f > 0.86 and r > 0.5:
                self.create_line(a - 3, b, a + 3, b, fill="#bdd5df", tags="weather")
            else:
                self.create_line(a, b, a + 2, b - 6 - r * 9, fill="#c3dbea", tags="weather")
        for x, y, r in self.dots[::-1][: scene.snow * 68]:
            a = (x + 0.039 * math.sin(t * 1.5 + 12 * y) + 0.025 * t) % 1 * w
            b = (y + t * (0.09 + 0.16 * r)) % 1 * h
            d = 1.4 + 3 * r * r
            self.create_oval(a, b, a + d, b + d, outline="", fill="#fafcff", tags="weather")
        animated = scene.rain or scene.snow or scene.bolt or scene.light == "sand"
        if self.winfo_ismapped() and not self.paused and animated:
            self.timer = self.after(40, self.tick)
