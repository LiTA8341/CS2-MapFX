import hashlib
import json
import tempfile
import unittest
import zlib
from pathlib import Path
from unittest.mock import patch

from mapfx import archive
from mapfx.archive import HEADER, INLINE, RECORD, SIGNATURE, VPK, Pack, check_key
from mapfx.effects import GROUND, MAPS, WEATHER
from mapfx.session import discover, launch_args, run
from mapfx.snow import apply_delta


def single(folder, stem, ext, body, *, external=False):
    tree = ext + b"\0" + folder + b"\0" + stem + b"\0"
    tree += RECORD.pack(zlib.crc32(body), 2, 0 if external else INLINE, 0, len(body) - 2, 65535)
    tree += body[:2] + bytes(3)
    data = b"" if external else body[2:]
    return HEADER.pack(SIGNATURE, 2, len(tree), len(data), 0, 0, 0) + tree + data


class LocalTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.game = self.root / "install/game/csgo"
        (self.game / "maps").mkdir(parents=True)
        (self.game / "gameinfo.gi").write_text("unchanged", encoding="utf-8")
        self.pack = single(b"mapfx", b"index", b"json", json.dumps({"files": {}}).encode())

    def test_workshop_volume(self):
        item = self.root / "steamapps/workshop/content/730/123456"
        item.mkdir(parents=True)
        outer = item / "123456_dir.vpk"
        part = item / "123456_000.vpk"
        outer.write_bytes(
            single(b"materials", b"map_visual_effects", b"vpk", self.pack, external=True)
        )
        part.write_bytes(self.pack[2:])
        with (
            patch.object(archive, "PACK_BYTES", len(self.pack)),
            patch.object(archive, "PACK_SHA256", hashlib.sha256(self.pack).hexdigest()),
        ):
            self.assertEqual(discover([self.root], self.root), (None, outer))
            self.assertEqual(Pack(outer, self.root).files, {})
        part.write_bytes(bytes(len(self.pack) - 2))
        with self.assertRaises(ValueError):
            VPK(outer).read(archive.NESTED[0])

    def test_weather_pack_direct_and_split_volume(self):
        item = self.root / "steamapps/workshop/content/730/3856473030"
        item.mkdir(parents=True)
        outer = item / "3856473030_dir.vpk"
        part = item / "3856473030_000.vpk"
        outer.write_bytes(
            single(b"materials", b"map_visual_effects", b"vpk", self.pack, external=True)
        )
        part.write_bytes(self.pack[2:])
        pin = (len(self.pack), hashlib.sha256(self.pack).hexdigest())
        with patch.object(archive, "WEATHER_PACK", pin):
            self.assertEqual(discover([self.root], self.root), (None, outer))
            self.assertEqual(archive.pack_size(outer), pin[0])
            self.assertEqual(Pack(outer, self.root).files, {})
            inner = self.root / archive.PACK_NAME
            self.assertEqual(archive.pack_size(inner), pin[0])
            self.assertEqual(Pack(inner, self.root).files, {})
            inner.write_bytes(self.pack[:-1] + bytes([self.pack[-1] ^ 1]))
            with self.assertRaisesRegex(ValueError, "资源包版本不匹配"):
                Pack(inner, self.root)

    def test_pack_size_and_hash_must_match_the_same_release(self):
        path = self.root / archive.PACK_NAME
        path.write_bytes(self.pack)
        digest = hashlib.sha256(self.pack).hexdigest()
        with (
            patch.object(archive, "FROST_PACK", (len(self.pack) + 1, digest)),
            patch.object(archive, "WEATHER_PACK", (len(self.pack), "0" * 64)),
            self.assertRaisesRegex(ValueError, "资源包版本不匹配"),
        ):
            Pack(path, self.root)

    def test_unsupported_workshop_payload_is_not_selected(self):
        folder = self.root / "steamapps/workshop/content/730/3856473030"
        folder.mkdir(parents=True)
        path = folder / "3856473030_dir.vpk"
        path.write_bytes(single(b"materials", b"map_visual_effects", b"vpk", self.pack))
        with patch.object(archive, "PACK_BYTES", len(self.pack) + 1):
            self.assertIsNone(discover([self.root], self.root)[1])
            with self.assertRaisesRegex(ValueError, "资源包版本不匹配"):
                Pack(path, self.root)
        self.assertFalse((self.root / archive.PACK_NAME).exists())

    def test_bad_package(self):
        path = self.root / "broken.vpk"
        path.write_bytes(self.pack)
        with (
            patch.object(archive, "PACK_BYTES", len(self.pack)),
            patch.object(archive, "PACK_SHA256", "bad"),
            self.assertRaises(ValueError),
        ):
            Pack(path, self.root)
        with self.assertRaises(ValueError):
            VPK(self.pack[:-2]).read("mapfx/index.json")
        with self.assertRaises(ValueError):
            apply_delta(b"", b"wrong", 1)

    def test_paths(self):
        for bad in (
            "/abs",
            "../foo",
            "x/y/../foo",
            "x//foo",
            r"x\foo",
            "d:stream",
            "file. ",
            "foo/bar.",
        ):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                check_key(bad)
        self.assertEqual(check_key("materials/a.vmat_c"), "materials/a.vmat_c")

    def test_export_wont_launch_or_overwrite(self):
        dest = self.root / "out"
        dest.mkdir()
        with (
            patch("mapfx.session.subprocess.run") as start,
            patch("mapfx.session.Pack"),
            patch("mapfx.session.compose") as build,
        ):

            def create(pack, csgo, body, *args):
                body.mkdir()
                (body / "file").write_bytes(b"ok")
                return 1

            build.side_effect = create
            for _ in range(2):
                run(self.game, "example.vpk", "de_mirage", "snow", "default", print, export_to=dest)
            self.assertEqual(len(list(dest.iterdir())), 2)
            build.side_effect = ValueError("bad pack")
            with self.assertRaises(ValueError):
                run(self.game, "bad.vpk", "de_mirage", "snow", "default", print, export_to=dest)
            with self.assertRaises(ValueError):
                run(
                    self.game, "bad.vpk", "de_mirage", "snow", "default", print, export_to=self.game
                )
            self.assertEqual(len(list(dest.iterdir())), 2)
            self.assertEqual((self.game / "gameinfo.gi").read_text(encoding="utf-8"), "unchanged")
            start.assert_not_called()

    def test_args_only(self):
        for name in MAPS:
            for ground in GROUND:
                for weather in WEATHER:
                    args = launch_args(self.game, self.root, name, weather, ground)
                    self.assertIn("-insecure", args)
                    self.assertIn("-worldwide", args)
                    self.assertEqual(args[-2:], ["+map", name])
        demo = launch_args(self.game, self.root, "de_dust2", "snow", "default", "custom.dem")
        self.assertTrue(demo[-1].endswith("mapfx_replay.dem"))
        self.assertNotIn("custom.dem", demo)
        with self.assertRaises(ValueError):
            launch_args(self.game, self.root, "bad name", "snow", "default")


if __name__ == "__main__":
    unittest.main()
