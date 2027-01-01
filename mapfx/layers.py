"""Read the optional scene layers from a version-pinned Workshop pack."""

import struct
import zlib
from pathlib import PurePosixPath

from .archive import check_key, require, sha

FOOTSTEPS = {
    "soundevents/game_sounds_footsteps.vsndevts_c",
    "surfaceproperties/surfaceproperties.vsurf_c",
    "scripts/surfaceproperties_footsteps.txt",
}


def check(condition):
    require(condition, "场景资源与基础地图或所选图层不匹配，请重新检测资源包。")


def restore_model(original, patch, spec):
    size = spec["size"]
    check(0 < size <= 64 * 1024**2 and len(patch) <= 64 * 1024**2)
    check(sha(original) == spec["source"] and sha(patch) == spec["patch"])
    decoder = zlib.decompressobj()
    delta = decoder.decompress(patch, size + 1)
    check(decoder.eof and not decoder.unused_data and len(delta) == size)
    bits = int.from_bytes(delta, "little") ^ int.from_bytes(original[:size], "little")
    result = bits.to_bytes(size, "little")
    check(sha(result) == spec["result"])
    return result


def adjust_highlights(data):
    # Only the verified Train grade has this exact scalar layout.
    if sha(data) != "7e1630dbf941fd5299d171960c20496228a498c9d43f22acc53a793505112236":
        return data
    out = bytearray(data)
    block = 32 + struct.unpack_from("<I", data, 32)[0]
    struct.pack_into("<4d", out, block + 368, 1.25, 5, 0.03375, 3.5)
    struct.pack_into("<d", out, block + 408, 0.165)
    out[block + 1587] = 5
    struct.pack_into("<I", out, block + 36, 42)
    for pos in (0, 36, block + 48, block + 52):
        struct.pack_into("<I", out, pos, struct.unpack_from("<I", data, pos)[0] + 8)
    out[block + 360 : block + 360] = struct.pack("<d", -0.75)
    check(sha(out) == "3698b7b3548263688d999f8899abb8d0249b1126ad02b99a1a0631cd117a053a")
    return bytes(out)


def layer_files(name, scene, profile, payload, pack):
    """Apply main-map patches in dependency order, returning their visual and audio recipes."""
    source = profile["main_source"]
    items = profile["loose_outer_replacements"]
    rows = {item["entry_path"]: item for item in items}
    check(len(rows) == len(items) and profile["status"] == "validated")
    check(all(row["status"] == "validated" for row in items))
    prefix = f"maps/{name}/"
    node = prefix + "worldnodes/n0.vwnod_c"
    entity = prefix + "entities/default_ents.vents_c"
    base = sha(payload(f"scene_v2/{name}.json"))
    surface = "wet" if name == "de_ancient" and scene.surface == "soaked" else scene.surface
    night = scene.light == "night_storm"
    visual, audio = {}, {}

    def load(folder):
        recipe = pack.json(f"weather_effects/scene_v2/{folder}/{name}.json")
        check(recipe["name"] == name and recipe["schema"] == 1 and recipe["status"] == "validated")
        check(recipe["source"] == source["source_package_sha256"])
        new = recipe["outputs"][source["expected_output_sha256"]]
        check(set(new) == {"expected_output_sha256", "expected_output_size"})
        source.update(new)
        return recipe

    def bind(key, folder, stamp):
        rows[key].update(
            status="validated",
            payload_relative_path=f"scene_v2/{folder}/{stamp}.bin",
            payload_sha256=stamp,
        )

    def change_node(recipe, folder, original_key):
        if node not in rows:
            original = recipe[original_key]
            rows[node] = dict(
                entry_path=node,
                original_sha256=original["original_sha256"],
                payload_sha256=original["original_sha256"],
            )
        bind(node, folder, recipe["nodes"][rows[node]["payload_sha256"]])

    if scene.dynamic_shadows:
        light = pack.json(f"weather_effects/scene_v2/dynamic/{name}.json")
        check(night and light["base_sha256"] == base and light["schema_version"] == 1)
        check(light["status"] == "validated")
        hosts = 7 if scene.rain else 6
        ground = "wet" if surface == "soaked" else surface
        suffix = "-frost" if scene.needs_frost_variant else ""
        output = light["outputs"][f"night_storm-{ground}-{hosts}{suffix}"]
        source.update(
            expected_output_sha256=output["expected_output_sha256"],
            expected_output_size=output["expected_output_size"],
        )
        key = PurePosixPath(rows[entity]["payload_relative_path"]).name
        rows[entity].update(
            payload_relative_path=f"scene_v2/dynamic/{key}",
            payload_sha256=light["entities"][key]["payload_sha256"],
        )

    if surface == "soaked":
        film = load("soaked")
        check(film["parent"] == base)
        a, b = film["nodes"]["night" if night else "day"]
        check(rows[node]["payload_sha256"] == a)
        bind(node, "soaked", b)
        for key in film["omit"]:
            check(key.startswith(prefix + "worldnodes/") and "_mesh_overlay" in key)
            del rows[key]
        for key, spec in film["models"].items():
            check(key.startswith(prefix + "worldnodes/n0_lr0_") and key.endswith(".vmdl_c"))
            check(key not in rows)
            rows[key] = dict(
                status="validated",
                entry_path=key,
                original_sha256=spec["source"],
                payload_relative_path=f"scene_v2/soaked/{spec['patch']}.bin",
                payload_sha256=spec["result"],
                model_delta=spec,
            )
        visual = film["visual"][str(scene.rain)]

    if surface in ("wet", "soaked"):
        steps = pack.json(f"weather_effects/scene_v2/wet_steps/{name}.json")
        check(steps["schema"] == 1 and steps["name"] == name and steps["status"] == "validated")
        check(steps["parent"] == base and steps["source"] == source["source_package_sha256"])
        if surface == "soaked":
            check(steps["soaked"] == sha(payload(f"scene_v2/soaked/{name}.json")))
        contact = steps["profiles"][surface]
        key = prefix + "world_physics.vmdl_c"
        check(key not in rows and contact["physics"]["entry_path"] == key)
        rows[key] = contact["physics"]
        output = contact["outputs"][source["expected_output_sha256"]]
        check(set(output) == {"expected_output_sha256", "expected_output_size"})
        source.update(output)
        audio = steps["audio"]
        check(
            set(audio)
            == {k for k in FOOTSTEPS if name != "de_dust2" or not k.startswith("scripts/")}
        )

    if scene.dynamic_shadows and name in ("de_dust2", "de_cache"):
        folder = "dynamic/walls" if name == "de_dust2" else "dynamic/cache_flicker"
        caster = load(folder)
        bind(entity, folder, caster["entities"][rows[entity]["payload_sha256"]])
        if name == "de_dust2":
            change_node(caster, folder, "original_node")

    if night and name in ("de_dust2", "de_inferno", "de_mirage", "de_nuke"):
        if surface == "dry" or (name == "de_nuke" and surface in ("wet", "soaked")):
            change_node(load("night_fixtures"), "night_fixtures", "original")

    profile["loose_outer_replacements"] = list(rows.values())
    return visual, audio


def add_surface_files(files, payload, visual, audio):
    for path, (before, after) in visual.items():
        check_key(path)
        check((sha(files[path]) if path in files else None) == before)
        value = payload(f"scene_v2/soaked/{after}.bin")
        check(sha(value) == after)
        files[path] = value
    for path, stamp in audio.items():
        check(path in FOOTSTEPS and path not in files)
        value = payload(f"scene_v2/wet_steps/{stamp}.bin")
        check(sha(value) == stamp)
        files[path] = value


def sand(pack, name, catalog, payload, skies, post_path, flash):
    data = pack.json("weather_effects/scene_v2/sand/manifest.json")
    check(data["status"] == "validated" and data["schema"] == 1)
    record = data["maps"][name]
    check(sha(payload(f"scene_v2/{name}.json")) == record["catalog"])
    check(record["source"] == catalog["source"]["source_package_sha256"])
    row = dict(catalog["entities"]["rain-6"])
    check(row["status"] == "validated")
    row.update(
        payload_relative_path=f"scene_v2/sand/{name}.vents_c", payload_sha256=record["entity"]
    )
    info = dict(
        catalog["source"],
        expected_output_sha256=record["main"],
        expected_output_size=record["size"],
    )
    profile = dict(status="validated", main_source=info, loose_outer_replacements=[row])

    def layer(key):
        value = payload("scene_v2/sand/" + key)
        check(sha(value) == data["layers"][key])
        return value

    style = record["style"]
    variant, sky, post = {
        "de_ancient": ("white", "ancient", "ancient"),
        "de_inferno": ("inferno", "inferno", "inferno"),
        "de_nuke": ("industrial", "industrial", "industrial"),
        "de_cache": ("cache", "industrial", "cache"),
    }.get(name, ("dust2", "sand", "dust2_fine"))
    files = dict.fromkeys(skies, layer(style + ".vmat_c"))
    files["materials/skybox/sky_overcast_01_exr_da4019b1.vtex_c"] = layer(sky + ".vtex_c")
    files[post_path] = layer(post + ".vpost_c")
    particles = "particles/insight_weather/"
    textures = "materials/insight_weather/sand/"
    files[particles + "sand_drift.vpcf_c"] = layer(variant + "_flow.vpcf_c")
    files[particles + "sand_grain.vpcf_c"] = layer(variant + "_grain.vpcf_c")
    files[particles + "sand_cloud.vpcf_c"] = layer(
        "cloud.vpcf_c" if variant == "dust2" else variant + "_cloud.vpcf_c"
    )
    yard = name in ("de_cache", "de_nuke")
    files[textures + "cloud.vtex_c"] = layer("nuke_ground.vtex_c" if yard else "cloud.vtex_c")
    for label in ("veil", "wisp"):
        files[textures + label + ".vtex_c"] = layer("dust2_" + label + ".vtex_c")
    off = payload("scene_v2/off.vpcf_c")
    for k in (flash, particles + "flakes_core.vpcf_c", particles + "flakes_edge.vpcf_c"):
        files[k] = off
    return profile, files
