"""Select one map profile and compose loose overrides in a fresh directory."""

from __future__ import annotations

import io
import tarfile
from pathlib import Path

from .archive import VPK, Pack, build_map, check_key, file_hash, require, sha
from .snow import apply_delta

MAPS = dict(
    de_dust2="Dust II",
    de_mirage="Mirage",
    de_inferno="Inferno",
    de_ancient="Ancient",
    de_anubis="Anubis",
    de_nuke="Nuke",
    de_cache="Cache",
)
WEATHER = dict(
    default="原始天气",
    rain="下雨",
    snow="下雪积雪",
    night_storm="夜间暴雨闪电",
    downpour="暴雨",
    thunderstorm="暴风雨",
    sleet="雨夹雪",
    blizzard="暴风雪",
    thundersnow="雷暴雨雪",
)
GROUND = dict(default="原始地面", waxed_reflection="打蜡反光", waxed_reflection_strong="加强反光")
BASE = dict(
    downpour="rain",
    thunderstorm="night_storm",
    sleet="rain",
    blizzard="snow",
    thundersnow="night_storm",
)
DROPS = "particles/rain_fx/rain_single_128.vpcf_c"
FLASH = "particles/mirage_storm/lightning.vpcf_c"
EDGE = "particles/rain_fx/rain_single_800.vpcf_c"
FLAKE = "materials/insight_weather/snowflake.vtex_c"
LAYERS = {
    "downpour": {DROPS: "downpour"},
    "thunderstorm": {DROPS: "downpour", FLASH: "lightning"},
    "sleet": {DROPS: "sleet", FLAKE: "snowflake", "particles/insight_weather/snow.vpcf_c": "snow"},
    "blizzard": {DROPS: "blizzard", EDGE: "blizzard_edge", FLAKE: "snowflake"},
    "thundersnow": {
        DROPS: "thundersnow",
        FLASH: "lightning",
        FLAKE: "snowflake",
        "particles/insight_weather/blizzard.vpcf_c": "blizzard",
    },
}


def checked(data, digest):
    require(sha(data) == digest, "效果资源与清单不匹配。")
    return data


def snow_files(pack, name):
    # Never extract tar paths onto the host filesystem.
    result = {}
    for part in ("shared", name):
        data = pack.read(f"weather_effects/snow/archives/{part}.tar.xz")
        with tarfile.open(mode="r:xz", fileobj=io.BytesIO(data)) as tar:
            for member in tar:
                if member.isfile():
                    result[member.name] = tar.extractfile(member).read()
    return result


def stage_weather(pack, csgo, destination, name, base):
    root = f"weather_effects/{base}/"
    primary = pack.json(root + "manifest.json")["maps"][name]
    path = csgo / "maps" / (name + ".vpk")
    digest = file_hash(path)
    for profile in [primary, *primary.get("source_variants", [])]:
        info = profile["main_source"]
        if (
            profile["status"] == "validated"
            and info["source_package_size"] == path.stat().st_size
            and digest == info["source_package_sha256"]
        ):
            break
    else:
        raise ValueError(f"{MAPS[name]} 的本机地图版本与资源包不匹配，请等待适配。")
    original = VPK(path)
    snow = snow_files(pack, name) if base == "snow" else {}

    def payload(key):
        return snow[key] if base == "snow" else pack.read(root + key)

    replacements = {}
    for row in profile["loose_outer_replacements"]:
        key = row["entry_path"]
        src = checked(original.read(key), row["original_sha256"])
        rel = row["payload_relative_path"]
        if delta := row.get("physics_delta"):
            patch = checked(payload(rel + ".delta"), delta["sha256"])
            body = apply_delta(src, patch, row["payload_size"])
        else:
            body = payload(rel)
        replacements[key] = checked(body, row["payload_sha256"])
    build_map(original, destination / "maps" / path.name, replacements, info)

    if base == "rain":
        return rain_effects(pack, csgo, name)
    rows = pack.json(root + "visuals.json")["maps"][name]
    return {row["target"]: checked(payload(row["payload"]), row["sha256"]) for row in rows}


def material(pack, name, effect):
    folder = f"map_materials/{effect}/"
    spec = pack.json(folder + "manifest.json")
    data = checked(pack.read(folder + "catalog.vpk"), spec["catalog_sha256"])
    catalog = VPK(data)
    items = spec["shared_entries"] + spec["maps"][name]
    return {row["target"]: checked(catalog.read(row["catalog"]), row["sha256"]) for row in items}


def rain_effects(pack, csgo, name):
    files = material(pack, name, "rain_puddles")
    files[DROPS] = pack.read("weather_effects/rain_particles/rain_single_128.vpcf_c")
    source = "lighting/postprocessing/de_train_prefab/de_train_postprocess.vpost_c"
    target = {
        "de_ancient": "de_ancient_postprocess_v1",
        "de_nuke": "de_nuke_post",
        "de_mirage": "de_mirage",
    }.get(name, name + "_prefab")
    package = VPK(csgo / "pak01_dir.vpk", {source})
    files[f"lighting/postprocessing/{name}_prefab/{target}.vpost_c"] = package.read(source)
    if name != "de_cache":
        blank = "materials/models/editor/editor_transparent.vmat_c"
        clear = VPK(csgo.parent / "core" / "pak01_dir.vpk", {blank}).read(blank)
        disk = {"de_nuke": "002", "de_inferno": "003"}.get(name, "001")
        files[f"materials/effects/glows/sun_disc_glow_{disk}.vmat_c"] = clear
        if name == "de_mirage":
            files["materials/effects/glows/sun_glow_001.vmat_c"] = clear
    return files


def compose(pack: Pack, csgo: Path, folder: Path, name, weather, ground, progress=lambda _: None):
    require(name in MAPS and weather in WEATHER and ground in GROUND, "无法识别的预设。")
    require(weather != "default" or ground != "default", "请至少选择一项天气或地面效果。")
    folder.mkdir()
    base = BASE.get(weather, weather)
    files = {}
    if base != "default":
        progress("校验原图，正在生成 " + MAPS[name] + " 副本…")
        files = stage_weather(pack, csgo, folder, name, base)
    progress("正在组合粒子和地面材质…")
    for target, layer in LAYERS.get(weather, {}).items():
        files[target] = pack.read("weather_effects/layers/" + layer + Path(target).suffix)
    if ground != "default":
        files.update(material(pack, name, "waxed_reflection"))
        if ground == "waxed_reflection_strong":
            files.update(material(pack, name, ground))
    for key, body in files.items():
        check_key(key)
        require(
            key.startswith(("materials/", "particles/", "models/", "lighting/"))
            and key.endswith((".vmat_c", ".vmdl_c", ".vtex_c", ".vpcf_c", ".vpost_c")),
            "资源类型超出范围。",
        )
        target = folder / key
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as handle:
            handle.write(body)
    return len(files)
