"""Run the desktop interface or perform an export without launching CS2."""

import argparse
import json
import tkinter as tk
from pathlib import Path

from mapfx import __version__
from mapfx.effects import GROUND, MAPS, WEATHER
from mapfx.session import discover, run
from mapfx.ui import Window


def main():
    parser = argparse.ArgumentParser(description="MapFX")
    parser.add_argument("--game", type=Path)
    parser.add_argument("--pack", type=Path)
    parser.add_argument("--export", type=Path, metavar="DIRECTORY")
    parser.add_argument("--map", choices=MAPS, default="de_dust2")
    parser.add_argument("--weather", choices=WEATHER, default="snow")
    parser.add_argument("--ground", choices=GROUND, default="default")
    parser.add_argument("--check-ui", type=Path, metavar="REPORT")
    options = parser.parse_args()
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
        app.choose(1, "sleet")
        app.choose(2, "waxed_reflection_strong")
        app.choose(0, "de_mirage")
        root.update_idletasks()
        options.check_ui.write_text(
            json.dumps(
                dict(
                    version=__version__,
                    selection=app.values,
                    tiles=len(app.tiles),
                    size=[root.winfo_reqwidth(), root.winfo_reqheight()],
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
