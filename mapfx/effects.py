"""Select one map profile and compose loose overrides in a fresh directory."""

from __future__ import annotations

import io
import tarfile
from dataclasses import replace
from pathlib import Path

from .archive import VPK, Pack, build_map, check_key, file_hash, require, sha
from .layers import (
    FOOTSTEPS,
    add_surface_files,
    adjust_highlights,
    layer_files,
    restore_model,
    sand,
)
from .scene import decode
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
GROUND = dict(default="原始反光", waxed_reflection="打蜡反光", waxed_reflection_strong="加强反光")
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
    snow = snow_files(pack, name) if base == "snow" else {}

    def payload(key):
        return snow[key] if base == "snow" else pack.read(root + key)

    rebuild(csgo, destination, name, primary, payload)
    if base == "rain":
        return rain_effects(pack, csgo, name)
    return visuals(pack, name, base, payload)


def visuals(pack, name, base, payload):
    rows = pack.json(f"weather_effects/{base}/visuals.json")["maps"][name]
    return {row["target"]: checked(payload(row["payload"]), row["sha256"]) for row in rows}


def rebuild(csgo, destination, name, primary, payload):
    path = csgo / "maps" / (name + ".vpk")
    digest = file_hash(path)
    for profile in [primary, *primary.get("source_variants", [])]:
        info = profile["main_source"]
        if (
            info["source_package_size"] == path.stat().st_size
            and digest == info["source_package_sha256"]
        ):
            require(profile["status"] == "validated", "该地图组合尚未验证。")
            break
    else:
        raise ValueError(f"{MAPS[name]} 的本机地图版本与资源包不匹配，请等待适配。")
    original = VPK(path)
    replacements = {}
    for row in profile["loose_outer_replacements"]:
        require(row.get("status") == "validated", "地图替换资源尚未验证。")
        key = row["entry_path"]
        src = checked(original.read(key), row["original_sha256"])
        rel = row["payload_relative_path"]
        if delta := row.get("physics_delta"):
            patch = checked(payload(rel + ".delta"), delta["sha256"])
            body = apply_delta(src, patch, row["payload_size"])
        elif model := row.get("model_delta"):
            body = restore_model(src, payload(rel), model)
        else:
            body = payload(rel)
        replacements[key] = checked(body, row["payload_sha256"])
    build_map(original, destination / "maps" / path.name, replacements, info)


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
    files.update(overcast(csgo, name))
    return files


def post_path(name):
    target = {
        "de_ancient": "de_ancient_postprocess_v1",
        "de_nuke": "de_nuke_post",
        "de_mirage": "de_mirage",
    }.get(name, name + "_prefab")
    return f"lighting/postprocessing/{name}_prefab/{target}.vpost_c"


def overcast(csgo, name, *, sand_only=False):
    files = {}
    if not sand_only:
        source = "lighting/postprocessing/de_train_prefab/de_train_postprocess.vpost_c"
        package = VPK(csgo / "pak01_dir.vpk", {source})
        files[post_path(name)] = package.read(source)
    if name != "de_cache":
        blank = "materials/models/editor/editor_transparent.vmat_c"
        clear = VPK(csgo.parent / "core" / "pak01_dir.vpk", {blank}).read(blank)
        disk = {"de_nuke": "002", "de_inferno": "003"}.get(name, "001")
        files[f"materials/effects/glows/sun_disc_glow_{disk}.vmat_c"] = clear
        if name == "de_mirage":
            files["materials/effects/glows/sun_glow_001.vmat_c"] = clear
    return files


def compose(pack: Pack, csgo: Path, folder: Path, name, weather, ground, progress=lambda _: None):
    require(name in MAPS and ground in GROUND, "无法识别的地图或反光档位。")
    scene = decode(weather)
    if weather not in WEATHER:
        weather = scene.encode()
    require(weather != "default" or ground != "default", "请至少选择一项场景效果。")
    if scene.light == "sand" or scene.surface == "soaked" or scene.dynamic_shadows:
        require(pack.weather_layers, "请选择 2027.01.01-mapfx.5 工坊资源包以使用新效果。")
    folder.mkdir()
    files = {}
    if weather != "default":
        progress("校验原图，正在生成 " + MAPS[name] + " 副本…")
        if weather in WEATHER:
            files = stage_weather(pack, csgo, folder, name, BASE.get(weather, weather))
            for target, layer in LAYERS.get(weather, {}).items():
                files[target] = pack.read("weather_effects/layers/" + layer + Path(target).suffix)
        else:
            files = stage_scene(pack, csgo, folder, name, scene)
    progress("正在组合粒子和地面材质…")
    if ground != "default":
        files.update(material(pack, name, "waxed_reflection"))
        if ground == "waxed_reflection_strong":
            files.update(material(pack, name, ground))
    for key, body in files.items():
        check_key(key)
        require(
            (
                key.startswith(("materials/", "particles/", "models/", "lighting/"))
                and key.endswith((".vmat_c", ".vmdl_c", ".vtex_c", ".vpcf_c", ".vpost_c"))
            )
            or (key in FOOTSTEPS and pack.weather_layers and scene.surface in ("wet", "soaked")),
            "资源类型超出范围。",
        )
        target = folder / key
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("xb") as handle:
            handle.write(body)
    return len(files)


SKIES = {
    "de_dust2": ("materials/skybox/sky_de_dust2.vmat_c",),
    "de_mirage": ("materials/skybox/sky_de_mirage.vmat_c",),
    "de_nuke": ("materials/skybox/sky_de_nuke.vmat_c",),
    "de_anubis": ("materials/skybox/sky_de_annubis.vmat_c",),
    "de_cache": ("materials/de_cache/sky/de_cache_sky_001.vmat_c",),
    "de_ancient": (
        "materials/skybox/sky_hr_aztec_02_lighting.vmat_c",
        "materials/skybox/sky_hr_aztec_02_v1.vmat_c",
    ),
    "de_inferno": (
        "materials/skybox/test/s2_de_inferno_sky01.vmat_c",
        "materials/skybox/skymodel_hosekwilkie_ref/"
        "skymodel_hosekwilkie_albedo_0_30_turbidity_02_0_elevation_65_0.vmat_c",
    ),
}
BOLT = "materials/nightstorm/bolt.vtex_c"


def stage_scene(pack, csgo, folder, name, scene):
    catalog = pack.json(f"weather_effects/scene_v2/{name}.json")
    winter = snow_files(pack, name) if "snow" in (scene.light, scene.surface) else {}

    def payload(key):
        if key.startswith("snow/"):
            return winter[key[5:]]
        return pack.read("weather_effects/" + key)

    if scene.light == "sand":
        profile, files = sand(pack, name, catalog, payload, SKIES[name], post_path(name), FLASH)
        files.update(overcast(csgo, name, sand_only=True))
        rebuild(csgo, folder, name, profile, payload)
        return files

    base = replace(scene, surface="wet") if scene.surface == "soaked" else scene
    profile = base.profile(catalog)
    visual, audio = {}, {}
    if pack.weather_layers:
        visual, audio = layer_files(name, scene, profile, payload, pack)
    rebuild(csgo, folder, name, profile, payload)
    files = scene_visuals(pack, csgo, name, base, winter, payload)
    add_surface_files(files, payload, visual, audio)
    if name == "de_anubis" and scene.light == "rain" and scene.surface == "soaked":
        files[post_path(name)] = adjust_highlights(files[post_path(name)])
    return files


def scene_visuals(pack, csgo, name, scene, winter, payload):
    files = {}
    dark = scene.light == "night_storm"
    wet = scene.surface == "wet"
    if dark or wet or scene.bolt:
        night = visuals(pack, name, "night_storm", lambda key: payload("night_storm/" + key))
        if dark:
            files.update(
                {
                    k: v
                    for k, v in night.items()
                    if not k.endswith(".vpcf_c") and "/ground_" not in k and k != BOLT
                }
            )
        if wet:
            donor = "outdoor_wet_v5" if name == "de_mirage" else name + "_mirage_storm_v1"
            ground = {
                k: v
                for k, v in night.items()
                if k.startswith(f"materials/rain_rework/{donor}/ground_")
            }
            require(ground, "资源包中缺少湿地材质。")
            files.update(ground)
        if scene.bolt:
            files[BOLT] = night[BOLT]

    sky = SKIES[name]
    if winter:
        for k, v in visuals(pack, name, "snow", winter.__getitem__).items():
            if k.endswith(".vpcf_c") or k == "materials/particle/rain_streak.vtex_c":
                continue
            environment = k in sky or k.startswith(
                ("materials/skybox/", "materials/effects/", "lighting/")
            )
            if (scene.light if environment else scene.surface) == "snow":
                files[k] = v
    if (wet and not dark) or scene.light == "rain":
        for k, v in material(pack, name, "rain_puddles").items():
            if k.endswith(".vpcf_c"):
                continue
            if scene.light == "rain" if k in sky else wet and not dark:
                files[k] = v
    if scene.light in ("rain", "snow"):
        for alias in sky[1:]:
            files.setdefault(alias, files[sky[0]])
    if scene.light == "rain":
        files.update(overcast(csgo, name))

    off = payload("scene_v2/off.vpcf_c")
    if scene.rain:
        files[DROPS] = payload(
            "layers/downpour.vpcf_c" if scene.rain == 2 else "rain_particles/rain_single_128.vpcf_c"
        )
    if scene.snow:
        files[FLAKE] = payload("layers/snowflake.vtex_c")
    for kind, heavy in (("core", "blizzard"), ("edge", "blizzard_edge")):
        layer = "snow" if scene.snow == 1 else heavy
        files[f"particles/insight_weather/flakes_{kind}.vpcf_c"] = (
            payload(f"layers/{layer}.vpcf_c") if scene.snow else off
        )
    files[FLASH] = (
        night[FLASH]
        if scene.bolt == 1
        else payload("layers/lightning.vpcf_c")
        if scene.bolt
        else off
    )
    return files
