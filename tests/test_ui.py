"""Hidden-window checks of MapFX choices. Never start CS2 or write to a Steam library."""

import unittest
from unittest.mock import patch

from mapfx.archive import FROST_PACK, PACK_BYTES, WEATHER_PACK
from mapfx.scene import decode

try:
    import tkinter as tk
except ImportError:
    tk = None


@unittest.skipIf(tk is None, "Tk is not installed")
class WindowTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from mapfx.ui import Window

        try:
            cls.root = tk.Tk()
        except tk.TclError as exc:
            raise unittest.SkipTest(str(exc)) from exc
        cls.root.withdraw()
        cls.addClassCleanup(cls.root.destroy)
        cls.app = Window(cls.root, scan=False)
        cls.tiles = {(field, key): button for button, field, key in cls.app.tiles}

    def setUp(self):
        self.app.set_path("pack", None)
        self.app.set_path("game", None)
        self.app.reset()
        self.app.choose("map", "de_dust2")

    def select_pack(self, size):
        with patch("mapfx.ui.pack_size", return_value=size):
            self.app.set_path("pack", "pack.vpk")

    def test_sand_illustration_keeps_finish_and_locks_precipitation(self):
        self.assertEqual(len(self.tiles), 28)
        self.assertIn("示意图", self.app.mode.get())
        self.app.choose("preset", "sleet")
        self.app.choose("finish", "waxed_reflection_strong")
        self.tiles["light", "sand"].invoke()
        self.assertEqual(self.app.values[1:], ["fx2.sand.dry.000", "waxed_reflection_strong"])
        for field in ("surface", "rain", "snow", "bolt"):
            for (group, _), button in self.tiles.items():
                if field == group:
                    self.assertEqual(button["state"], "disabled")
        self.app.choose("rain", 2)
        self.assertEqual(self.app.values[1], "fx2.sand.dry.000")
        self.assertEqual(self.app.save["state"], "disabled")
        self.tiles["light", "day"].invoke()
        self.assertEqual(self.tiles["rain", 2]["state"], "normal")

    def test_older_packs_require_a_compatible_choice(self):
        self.app.set_path("game", "csgo")
        self.select_pack(WEATHER_PACK[0])
        self.tiles["light", "sand"].invoke()
        self.assertEqual(self.app.save["state"], "normal")
        for size in (PACK_BYTES, FROST_PACK[0]):
            self.select_pack(size)
            self.assertIn("mapfx.5", self.app.mode.get())
            self.assertEqual(self.tiles["light", "sand"]["state"], "disabled")
            self.assertEqual(self.tiles["surface", "soaked"]["state"], "disabled")
            self.assertEqual(self.app.launch["state"], "disabled")
            self.assertEqual(self.app.save["state"], "disabled")
            self.tiles["light", "rain"].invoke()
            self.tiles["surface", "wet"].invoke()
            self.assertEqual(decode(self.app.values[1]).surface, "wet")
            self.assertEqual(self.app.save["state"], "normal")
            self.select_pack(WEATHER_PACK[0])
            self.tiles["surface", "soaked"].invoke()
            self.assertEqual(decode(self.app.values[1]).surface, "soaked")

    def test_map_specific_preview_and_ancient_wet_fallback(self):
        canvas = self.app.canvas
        with (
            patch.object(canvas, "winfo_width", return_value=400),
            patch.object(canvas, "winfo_height", return_value=205),
        ):
            self.app.choose("light", "sand")
            colors = {}
            for name in ("dust2", "mirage", "anubis", "inferno", "ancient", "nuke", "cache"):
                self.app.choose("map", "de_" + name)
                colors[name] = canvas.itemcget(canvas.find_all()[0], "fill")
                self.assertTrue(canvas.find_withtag("weather"))
            self.assertEqual(colors["dust2"], colors["mirage"])
            self.assertEqual(colors["dust2"], colors["anubis"])
            self.assertEqual(len(set(colors.values())), 5)
            self.app.choose("light", "day")
            self.app.choose("surface", "wet")
            wet_count = len(canvas.find_all())
            self.app.choose("surface", "soaked")
            self.assertGreater(len(canvas.find_all()), wet_count)
            self.app.choose("map", "de_ancient")
            self.assertIn("沿用湿地", self.app.summary["text"])
            self.assertEqual(decode(self.app.values[1]).surface, "soaked")
            count = len(canvas.find_all())
            self.app.choose("surface", "wet")
            self.assertEqual(len(canvas.find_all()), count)
