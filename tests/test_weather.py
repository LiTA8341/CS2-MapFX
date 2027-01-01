import tempfile
import unittest
import zlib
from pathlib import Path
from types import SimpleNamespace

from main import parse_args
from mapfx.archive import sha
from mapfx.effects import compose
from mapfx.layers import add_surface_files, restore_model
from mapfx.scene import decode


class WeatherTests(unittest.TestCase):
    def test_sand_combinations(self):
        self.assertEqual(parse_args(["--light", "sand"]).weather, "fx2.sand.dry.000")
        for value in ("wet.000", "dry.100", "dry.010", "dry.001", "soaked.000"):
            with self.assertRaises(ValueError):
                decode("fx2.sand." + value)

    def test_soaked_and_rain_are_independent(self):
        for level in range(3):
            cli = parse_args(["--light", "rain", "--surface", "soaked", "--rain", str(level)])
            self.assertEqual(cli.weather, f"fx2.rain.soaked.{level}00")
            self.assertEqual(decode(cli.weather).encode(), cli.weather)

    def test_old_packs_fail_before_creating_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "preview"
            for effect in ("fx2.sand.dry.000", "fx2.day.soaked.000"):
                with self.assertRaisesRegex(ValueError, "mapfx.5"):
                    compose(
                        SimpleNamespace(weather_layers=False),
                        None,
                        output,
                        "de_mirage",
                        effect,
                        "default",
                    )
                self.assertFalse(output.exists())

    def test_model_patch_rejects_extra_data(self):
        source = b"pre"
        patch = zlib.compress(b"\x01" * 5)
        spec = dict(source=sha(source), patch=sha(patch), size=5, result=sha(b"qsd\x01\x01"))
        self.assertEqual(restore_model(source, patch, spec), b"qsd\x01\x01")
        with self.assertRaises(ValueError):
            restore_model(source, patch + b"x", dict(spec, patch=sha(patch + b"x")))

    def test_only_the_verified_footsteps_script_is_allowed(self):
        files = {}
        with self.assertRaises(ValueError):
            add_surface_files(files, lambda _: b"body", {}, {"scripts/other.txt": sha(b"body")})
        self.assertFalse(files)
        key = "scripts/surfaceproperties_footsteps.txt"
        add_surface_files(files, lambda _: b"body", {}, {key: sha(b"body")})
        self.assertEqual(files, {key: b"body"})
