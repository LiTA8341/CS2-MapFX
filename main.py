"""Run the desktop interface or perform an export without launching CS2."""

import argparse
import json
import tkinter as tk
from dataclasses import replace
from pathlib import Path

from mapfx import __version__
from mapfx.effects import GROUND, MAPS, WEATHER
from mapfx.scene import LEVEL, LIGHT, SURFACE, decode
from mapfx.session import discover, run
from mapfx.ui import Window


def parse_args(args=None):
    parser = argparse.ArgumentParser(description="MapFX")
    parser.add_argument("--game", type=Path)
    parser.add_argument("--pack", type=Path)
    parser.add_argument("--export", type=Path, metavar="DIRECTORY")
    parser.add_argument("--map", choices=MAPS, default="de_dust2")
    parser.add_argument("--weather", help="旧预设或 fx2 场景编码")
    parser.add_argument("--light", choices=LIGHT)
    parser.add_argument("--surface", choices=SURFACE)
    parser.add_argument(
        "--dynamic-shadows", action="store_true", default=None, help="在夜景中开启动态投影"
    )
    for field in ("rain", "snow", "bolt"):
        parser.add_argument("--" + field, choices=LEVEL, type=int)
    parser.add_argument("--ground", choices=GROUND, default="default")
    parser.add_argument("--check-ui", type=Path, metavar="REPORT")
    options = parser.parse_args(args)
    override = {
        k: getattr(options, k)
        for k in ("light", "surface", "rain", "snow", "bolt", "dynamic_shadows")
        if getattr(options, k) is not None
    }
    try:
        if options.weather is None:
            options.weather = "default" if override else "snow"
        scene = decode(options.weather)
        if override or options.weather not in WEATHER:
            options.weather = replace(scene, **override).encode()
    except ValueError as exc:
        parser.error(str(exc))
    return options


def main():
    options = parse_args()
    if options.export:
        game, pack = options.game, options.pack
        if not game or not pack:
            g, p = discover()
            game, pack = game or g, pack or p
        result = run(
            game,
            pack,
            options.map,
            options.weather,
            options.ground,
            lambda _: None,
            export_to=options.export,
        )
        print(result)
        return
    try:
        from ctypes import windll

        windll.shell32.SetCurrentProcessExplicitAppUserModelID("LiTA8341.MapFX")
    except (ImportError, AttributeError):
        pass
    root = tk.Tk()
    root.withdraw()
    app = Window(root, scan=not options.check_ui)
    for i, v in enumerate([options.map, options.weather, options.ground]):
        app.values[i] = v
    app.refresh()
    for key, path in [("game", options.game), ("pack", options.pack)]:
        if path:
            app.manual.add(key)
            app.set_path(key, path)
    if options.check_ui:
        app.layout(660)
        app.layout(1024)
        app.choose("preset", "sleet")
        app.choose("finish", "waxed_reflection_strong")
        app.choose("map", "de_mirage")
        app.choose("bolt", 2)
        app.toggle()
        root.update_idletasks()
        options.check_ui.write_text(
            json.dumps(
                dict(
                    version=__version__,
                    selection=app.values,
                    tiles=len(app.tiles),
                    geometry=root.geometry(),
                    mode=app.mode.get(),
                )
            ),
            encoding="utf-8",
        )
        root.destroy()
        return
    root.deiconify()
    root.mainloop()


if __name__ == "__main__":
    main()
