"""MapFX scene tokens shared by the editor, export and offline launch."""

import re
from dataclasses import dataclass

from .archive import require

LIGHT = dict(day="原版", rain="阴天", snow="冬日", night_storm="夜景", sand="扬沙")
SURFACE = dict(dry="原始", wet="湿地", soaked="全景湿润", snow="积雪")
LEVEL = {0: "关闭", 1: "普通", 2: "加强"}
PRESETS = dict(
    default="day.dry.000",
    rain="rain.wet.100",
    snow="snow.snow.010",
    night_storm="night_storm.wet.101",
    downpour="rain.wet.200",
    thunderstorm="night_storm.wet.202",
    sleet="rain.wet.110",
    blizzard="snow.snow.020",
    thundersnow="night_storm.wet.222",
)


@dataclass(frozen=True)
class Scene:
    light: str
    surface: str
    rain: int
    snow: int
    bolt: int
    dynamic_shadows: bool = False

    def __post_init__(self):
        require(
            self.light in LIGHT
            and self.surface in SURFACE
            and all(type(x) is int and x in LEVEL for x in (self.rain, self.snow, self.bolt)),
            "环境、地表或粒子档位无效。",
        )

        require(
            type(self.dynamic_shadows) is bool
            and (not self.dynamic_shadows or self.light == "night_storm"),
            "仅夜景支持动态投影。",
        )
        if self.light == "sand":
            require(
                self.surface == "dry" and not any((self.rain, self.snow, self.bolt)),
                "扬沙需要原始地表，且关闭降水和闪电。",
            )

    @property
    def token(self):
        suffix = ".dyn" if self.dynamic_shadows else ""
        return f"{self.light}.{self.surface}.{self.rain}{self.snow}{self.bolt}{suffix}"

    def encode(self):
        if self.token == PRESETS["default"]:
            return "default"
        return "fx2." + self.token

    @property
    def needs_frost_variant(self):
        # Rain takes precedence over player frost, even under winter lighting.
        winter = self.light == "snow"
        frost = not self.rain and (winter or self.snow > 0 or self.surface == "snow")
        return frost != winter

    def profile(self, catalog):
        # Only rain changes rain traces. The other emitters can use the off particle.
        hosts = 7 if self.rain else 6
        mask = hosts + (8 if self.surface == "snow" else 0)
        pair = f"{self.light}-{self.surface}"
        variant = catalog
        if self.needs_frost_variant and "frost_variants" in catalog:
            variant = catalog["frost_variants"]
            require(
                isinstance(variant, dict) and variant.get("schema_version") == 1, "请更新结霜资源。"
            )
        output = variant["outputs"][f"{pair}-{hosts}"]
        entity = variant["entities"][f"{self.light}-{mask}"]
        if variant is not catalog:
            require(entity.get("status") == "validated", "结霜资源尚未验证。")
        require(output.get("status") == "validated", "该地图组合尚未验证。")
        return dict(
            status=output["status"],
            main_source={**catalog["source"], **output},
            loose_outer_replacements=[
                entity,
                *catalog["ground"][pair],
            ],
        )


def decode(weather):
    token = "fx2." + PRESETS[weather] if weather in PRESETS else weather
    token, dynamic = token.removesuffix(".dyn"), token.endswith(".dyn")
    match = re.fullmatch(r"fx2\.([a-z_]+)\.([a-z]+)\.([012])([012])([012])", token)
    if not match:
        raise ValueError("无法识别的天气组合。")
    light, surface, *levels = match.groups()
    return Scene(light, surface, *map(int, levels), dynamic_shadows=dynamic)
