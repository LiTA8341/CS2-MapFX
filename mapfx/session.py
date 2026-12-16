"""Steam library discovery, local export and optional process-scoped preview."""

from __future__ import annotations

import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

from .archive import LAYERED_BYTES, PACK_NAME, Pack, pack_size, require
from .effects import GROUND, MAPS, compose
from .scene import decode


def steam_libraries():
    if sys.platform != "win32":
        return
    import winreg

    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
            home = Path(winreg.QueryValueEx(key, "SteamPath")[0])
    except OSError:
        return
    yield home
    try:
        config = (home / "steamapps/libraryfolders.vdf").read_text(encoding="utf-8-sig")
    except OSError:
        return
    for match in re.finditer(r'"path"\s+"([^"]+)"', config):
        folder = Path(match[1].replace("\\\\", "\\"))
        if folder.is_absolute() and folder != home:
            yield folder


def normalize_game(folder):
    for suffix in (
        "",
        "csgo",
        "game/csgo",
        "steamapps/common/Counter-Strike Global Offensive/game/csgo",
    ):
        path = folder / suffix
        if (path / "gameinfo.gi").is_file() and (path / "maps").is_dir():
            return path.resolve()
    raise ValueError("请选择 CS2 安装目录或 game/csgo 文件夹。")


def discover(libraries=None, app=None):
    roots = list(steam_libraries() if libraries is None else libraries)
    if app is None:
        app = (
            Path(sys.executable).parent
            if getattr(sys, "frozen", False)
            else Path(__file__).resolve().parents[1]
        )
    game = pack = None
    for root in roots:
        try:
            game = normalize_game(root)
            break
        except (OSError, ValueError):
            pass
    # A loose legacy file next to the app must not hide a newer Workshop copy.
    try:
        if (app / PACK_NAME).is_file():
            pack = app / PACK_NAME
            if pack_size(pack) == LAYERED_BYTES:
                return game, pack
    except (OSError, ValueError, struct.error):
        pack = None
    for root in roots:
        workshop = root / "steamapps/workshop/content/730"
        for item in workshop.glob("*"):
            if not item.name.isdecimal():
                continue
            for candidate in (
                item / PACK_NAME,
                item / "materials" / PACK_NAME,
                *item.glob("*_dir.vpk"),
            ):
                try:
                    if not candidate.is_file():
                        continue
                    if pack_size(candidate) == LAYERED_BYTES:
                        return game, candidate
                    pack = pack or candidate
                except (OSError, ValueError, struct.error):
                    continue
    return game, pack


def launch_args(csgo, folder, name, weather, ground, demo=None):
    require(name in MAPS and ground in GROUND, "未知的地图或效果。")
    require(
        folder.is_absolute() and not re.search(r'[;+"]|[\x00-\x1f]', str(folder)),
        "临时目录包含特殊字符。",
    )
    exe = csgo.parent / "bin/win64/cs2.exe"
    args = [
        str(exe),
        "-steam",
        "-insecure",
        "-worldwide",
        "-novid",
        "-insert_search_path",
        str(folder),
        "+sv_lan",
        "1",
    ]
    night = decode(weather).light == "night_storm"
    if night or ground != "default":
        args.extend(
            [
                "+sv_cheats",
                "1",
                "+mat_fullbright",
                "0",
                "+r_rendersun",
                "0",
                "+r_directlighting",
                "1" if night else "0",
                "+r_indirectlighting",
                "1",
            ]
        )
    if demo:
        args.extend(["+playdemo", str(folder / "mapfx_replay.dem")])
    else:
        args.extend(["+map", name])
    return args


def check_running():
    import csv

    system = Path(os.environ["SystemRoot"]) / "System32/tasklist.exe"
    raw = subprocess.check_output(
        [str(system), "/FO", "CSV", "/NH"], creationflags=subprocess.CREATE_NO_WINDOW
    )
    names = {
        row[0].lower()
        for row in csv.reader(raw.decode("mbcs", errors="replace").splitlines())
        if len(row) >= 5
    }
    require(names and "steam.exe" in names, "请先登录 Steam。")
    require(
        not names.intersection(
            {
                "cs2.exe",
                "cs2_workshop_tools.exe",
                "faceit.exe",
                "faceitclient.exe",
                "faceitservice.exe",
                "5eclient.exe",
                "5exray.exe",
                "b5csgo.exe",
                "b5gameservice.exe",
                "完美世界竞技平台.exe",
                "pwautil.exe",
                "pwautil64.exe",
            }
        ),
        "请先退出 CS2、工坊工具或第三方对战平台。",
    )


def run(game, package, name, weather, ground, progress, *, export_to=None, demo=None):
    """Exports are always explicit. Only the preview branch may start CS2."""
    require(game and package, "请先选择 CS2 和资源包。")
    csgo = normalize_game(Path(game))
    if export_to is None:
        check_running()
        if demo:
            require(
                Path(demo).suffix.lower() == ".dem" and Path(demo).is_file(),
                "请选择未压缩的 .dem 文件。",
            )
    else:
        export_to = Path(export_to).resolve(strict=True)
        require(
            export_to.is_dir() and not export_to.is_relative_to(csgo.parent.parent),
            "请选择游戏安装目录以外的位置。",
        )

    progress("正在校验资源包…")
    with tempfile.TemporaryDirectory(prefix="MapFX-") as temp:
        pack = Pack(Path(package), Path(temp))
        if export_to is not None:
            # A failed composition leaves no partial preset in the destination.
            with tempfile.TemporaryDirectory(dir=export_to, prefix=".mapfx-build-") as staging:
                body = Path(staging) / "content"
                count = compose(pack, csgo, body, name, weather, ground, progress)
                dest = export_to / f"MapFX-{name}-{weather}-{ground}-{uuid.uuid4().hex[:6]}"
                body.rename(dest)
                return f"已导出 {count} 项效果资源\n{dest}"
        folder = Path(temp) / "content"
        compose(pack, csgo, folder, name, weather, ground, progress)
        if demo:
            progress("正在制作 Demo 工作副本…")
            shutil.copyfile(demo, folder / "mapfx_replay.dem")
        args = launch_args(csgo, folder, name, weather, ground, demo)
        require(Path(args[0]).is_file(), "找不到 cs2.exe。")
        check_running()
        progress("离线预览中，退出游戏后清理临时文件…")
        result = subprocess.run(args, cwd=csgo.parent, check=False)
        require(result.returncode == 0, f"CS2 已退出，返回码 {result.returncode}。")
    return "预览进程已退出，临时目录已清理。"
