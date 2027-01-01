import hashlib
import itertools
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from test_local import single

from mapfx import archive
from mapfx.scene import LIGHT, SURFACE, Scene


class FrostTests(unittest.TestCase):
    def test_layer_matrix_with_and_without_frost_catalog(self):
        for fields in itertools.product(
            LIGHT.keys() - {"sand"}, SURFACE.keys() - {"soaked"}, range(3), range(3), range(3)
        ):
            scene = Scene(*fields)
            light, surface, rain, snow, _ = fields
            host = 7 if rain else 6
            mask = host + (8 if surface == "snow" else 0)
            pair = f"{light}-{surface}"

            def branch(label):
                return {
                    "entities": {f"{light}-{mask}": {"status": "validated", "id": label}},
                    "outputs": {f"{pair}-{host}": {"status": "validated", "id": label}},
                }

            catalog = dict(source={}, ground={pair: ["ground"]}, **branch("base"))
            self.assertEqual(scene.profile(catalog)["main_source"]["id"], "base")
            catalog["frost_variants"] = dict(schema_version=1, **branch("frost"))
            override = (rain > 0) if light == "snow" else (not rain and (snow or surface == "snow"))
            expected = "frost" if override else "base"
            profile = scene.profile(catalog)
            entity, ground = profile["loose_outer_replacements"]
            self.assertEqual(
                (profile["main_source"]["id"], entity["id"], ground), (expected, expected, "ground")
            )

    def test_candidate_not_enabled_by_matching_pack_hash(self):
        variant = dict(
            schema_version=1,
            entities={"day-6": {"status": "validated"}},
            outputs={"day-dry-6": {"status": "candidate_requires_in_game_gate"}},
        )
        catalog = dict(source={}, ground={"day-dry": []}, frost_variants=variant)
        scene = Scene("day", "dry", 0, 1, 0)
        with self.assertRaises(ValueError):
            scene.profile(catalog)
        variant["outputs"]["day-dry-6"]["status"] = "validated"
        variant["entities"]["day-6"]["status"] = "unverified"
        with self.assertRaises(ValueError):
            scene.profile(catalog)

    def test_secondary_pack_pin_checks_size_and_hash(self):
        body = single(b"mapfx", b"index", b"json", json.dumps({"files": {}}).encode())
        pin = (len(body), hashlib.sha256(body).hexdigest())
        with tempfile.TemporaryDirectory() as folder, patch.object(archive, "FROST_PACK", pin):
            root = Path(folder)
            p = root / "pack.vpk"
            p.write_bytes(body)
            self.assertEqual(archive.Pack(p, root).files, {})
            outer = root / "3856473030_dir.vpk"
            outer.write_bytes(single(b"materials", b"map_visual_effects", b"vpk", body))
            self.assertEqual(archive.Pack(outer, root).files, {})
            p.write_bytes(body[:-1] + bytes([body[-1] ^ 1]))
            with self.assertRaises(ValueError):
                archive.Pack(p, root)
