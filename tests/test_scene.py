import itertools
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from main import parse_args
from mapfx import archive, effects, session
from mapfx.scene import LIGHT, PRESETS, SURFACE, Scene, decode


class SceneTests(unittest.TestCase):
    def test_tokens(self):
        scenes = set()
        for fields in itertools.product(
            LIGHT.keys() - {"sand"}, SURFACE.keys() - {"soaked"}, range(3), range(3), range(3)
        ):
            scene = Scene(*fields)
            self.assertEqual(decode(scene.encode()), scene)
            scenes.add(scene.encode())
        self.assertEqual(len(scenes), 324)
        self.assertEqual(PRESETS.keys(), effects.WEATHER.keys())
        for key in PRESETS:
            self.assertEqual(decode(key).token, PRESETS[key])
        for token in ("fx2.day.day.000", "fx2.day.dry.001\n", "fx2.rain.wet.301", "../bad"):
            with self.assertRaises(ValueError):
                decode(token)

    def test_cli(self):
        self.assertEqual(parse_args([]).weather, "snow")
        self.assertEqual(parse_args(["--rain", "2"]).weather, "fx2.day.dry.200")
        self.assertEqual(
            parse_args(["--weather", "snow", "--light", "night_storm", "--bolt", "1"]).weather,
            "fx2.night_storm.snow.011",
        )
        self.assertEqual(parse_args(["--weather", "sleet"]).weather, "sleet")
        self.assertEqual(parse_args(["--weather", "fx2.day.dry.000"]).weather, "default")

    def test_profile(self):
        c = dict(
            source={"version": 2},
            ground={"night_storm-snow": ["physics"]},
            entities={"night_storm-14": "dry", "night_storm-15": "rain"},
            outputs={
                "night_storm-snow-6": {"status": "validated"},
                "night_storm-snow-7": {"status": "validated"},
            },
        )
        for level, expected in enumerate(("dry", "rain", "rain")):
            scene = Scene("night_storm", "snow", level, 1, 2)
            self.assertEqual(scene.profile(c)["loose_outer_replacements"], [expected, "physics"])
        c["outputs"]["night_storm-snow-7"]["status"] = "unverified"
        with self.assertRaises(ValueError):
            scene.profile(c)

    def test_separate_particles(self):
        def payload(key):
            return key.encode()

        for rain, snow, bolt in itertools.product(range(3), repeat=3):
            with patch(
                "mapfx.effects.visuals",
                return_value={effects.FLASH: b"light", effects.BOLT: b"tex"},
            ):
                result = effects.scene_visuals(
                    None, None, "de_mirage", Scene("day", "dry", rain, snow, bolt), {}, payload
                )
            self.assertEqual(effects.DROPS in result, bool(rain))
            self.assertEqual(effects.FLAKE in result, bool(snow))
            self.assertEqual(effects.BOLT in result, bool(bolt))
            self.assertEqual(
                result[effects.FLASH],
                (b"scene_v2/off.vpcf_c", b"light", b"layers/lightning.vpcf_c")[bolt],
            )
            for suffix in ("core", "edge"):
                key = f"particles/insight_weather/flakes_{suffix}.vpcf_c"
                self.assertEqual(result[key] == b"scene_v2/off.vpcf_c", not snow)

    def test_discovery_skips_incompatible_loose_pack(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / "steamapps/workshop/content/730/3856473030"
            folder.mkdir(parents=True)
            new = folder / archive.PACK_NAME
            old = root / archive.PACK_NAME
            old.write_bytes(b"a")
            new.write_bytes(b"bb")
            with patch.object(archive, "PACK_BYTES", 2):
                self.assertEqual(session.discover([root], root)[1], new)
                new.unlink()
                self.assertIsNone(session.discover([root], root)[1])

    def test_explicit_scene_and_named_preset_take_separate_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            with (
                patch("mapfx.effects.stage_weather", return_value={}) as preset,
                patch("mapfx.effects.stage_scene", return_value={}) as scene,
            ):
                pack = object()
                effects.compose(pack, None, Path(tmp) / "preset", "de_cache", "rain", "default")
                preset.assert_called_once()
                scene.assert_not_called()
                effects.compose(
                    pack, None, Path(tmp) / "scene", "de_cache", "fx2.rain.wet.100", "default"
                )
                scene.assert_called_once()
                preset.assert_called_once()
