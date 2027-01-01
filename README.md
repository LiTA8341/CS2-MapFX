# CS2 MapFX

用于 Windows 的 CS2 地图特效工具。分别调整环境、地表、反光、雨、雪与闪电，为所选地图生成独立的本地资源目录。可用于离线场景和 Demo 回放预览。

[Windows x64 便携版发布页](https://github.com/LiTA8341/CS2-MapFX/releases) · [MIT 许可](LICENSE)

**启动器和仓库均不附带地图、模型、材质、粒子或贴图。** 需要自行安装 CS2 并另行取得兼容的 [Map Visual Effects Pack](https://steamcommunity.com/sharedfiles/filedetails/?id=3856473030)。仅下载启动器无法生成效果。

## 使用

1. 解压整个 ZIP，运行 `MapFX.exe`。无需单独安装 Python。
2. 程序会在 Steam 库中查找 CS2 及兼容的工坊包。也可以手动选择 CS2 安装目录，再选择 `map_visual_effects.vpk` 或工坊的 `*_dir.vpk`。分卷文件应保留在原目录。
3. 选择地图后直接调整场景参数，或从右侧菜单选择原有天气预设。动态示意图可暂停，展示各层强度与搭配，不代表游戏内地图、光照与粒子的精确效果。**导出到文件夹** 会在所选位置新建一个目录，不会启动游戏。请使用游戏目录以外的位置，并为每个组合预留约 1 GB 空间。读取新版工坊分卷时，另需约 835 MB 临时空间。
4. 如需尝试 **离线启动**，先退出 CS2 和第三方对战平台。Demo 可留空，也可选择与地图匹配的本地 `.dem` 文件。预览会把 Demo 复制到临时目录，需要额外的磁盘空间。

| 选项 | 可选内容 |
| --- | --- |
| 地图 | Dust II、Mirage、Inferno、Ancient、Anubis、Nuke、Cache |
| 环境 | 原版、阴天、冬日、夜景、扬沙 |
| 地表 | 原始、湿地、全景湿润、积雪 |
| 夜景动态投影 | 仅夜景可选，默认关闭 |
| 反光 | 原始反光、打蜡反光、加强反光 |
| 降雨、降雪、闪电 | 各自关闭、普通、加强，可同时启用 |

### 新版场景

使用工坊包 `mapfx.5` 时，选择地图后可以直接调整以下效果。

- **扬沙** 会使用原始地表，关闭雨、雪和闪电，反光仍可单独选择。Dust II、Mirage 和 Anubis 使用暖色风沙，Inferno 使用陶土色扬尘，Ancient 使用白雾，Nuke 和 Cache 使用青灰雾。
- **全景湿润** 在湿地基础上扩大湿润范围。Ancient 沿用原湿地。新版分层设置中，湿地和全景湿润均带踩水声，停雨后也会保留。
- **动态投影** 仅在夜景下提供。开启后会增加实时阴影的渲染开销。离线启动会自动设置阴影参数。若自行加载导出的动态投影目录，请在离线启动参数中加上 `+lb_dynamic_shadow_resolution_base_cmp_shadowmapsize 1`。

### 资源兼容

MapFX 0.2.2 可读取以下三个工坊版本。请在 Steam 中订阅工坊条目，下载完成后点击“重新检测”。工具不会自动订阅或下载。可以选择内层包，也可以选择工坊分卷的 `*_dir.vpk`。导出和离线启动前会校验内层包的大小和 SHA-256。

| 工坊资源包 | 内层包字节数 | 内层包 SHA-256 |
| --- | ---: | --- |
| `2027.01.01-mapfx.5` | 835430257 | `61e51b609778d56a7f8490a175567a07277be8633b24b96b0c7f7819f3c41259` |
| `2026.12.25-mapfx.4` | 338969374 | `cca8d90420f94e8b5c2544c143cbafc5e39ad822d4605fe373baf178127d9d46` |
| `2026.12.17-mapfx.3` | 329793498 | `b96d24a8af7c59f1ecc59d5190fceb43629e1362c537618263086aa54403232d` |

0.2.2 增加了对工坊包 `2027.01.01-mapfx.5` 的支持和相关场景选项，保留原有天气预设。0.2.1 用户在工坊更新至该版本后需更新工具才能读取新包。

`mapfx.4` 和 `mapfx.5` 会自动处理武器和手套的雨雪效果。开启降雨时只显示水珠，即使同时选择降雪、积雪地表或冬日光照也不会结霜。没有降雨时，降雪、积雪地表或冬日光照都可触发结霜。阴天、湿地本身不会触发淋雨。旧资源包保持原有效果。

从菜单选择天气预设时使用该预设的地图配置。调整环境、地表或任一粒子后切换为分层合成，反光可单独调整。

### 预览版限制

- 天气重建要求本机地图与资源包记录的版本匹配。游戏更新后可能需要新版资源包和工具。工具不改写原版地图、原始 Demo 或 `gameinfo.gi`。导出的文件仅供本机使用。
- **离线启动尚未进行游戏内验证。** 实验入口使用 `-insecure -worldwide` 和 `-insert_search_path`，只为本次进程指定临时目录。游戏可能忽略该路径。请勿加入在线服务器。退出进程后工具会清理预览目录。恢复原始效果时从 Steam 正常启动即可。
- 预览版不含录制、蓝绿幕或自定义天空盒功能。工具与 Valve 无隶属关系。

## 从源码运行

使用 64 位 Windows 和 CPython 3.12，保留 Python 安装器的 Tcl/Tk 组件。以下命令适用于 PowerShell。

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe main.py
```

仅导出文件的示例

```powershell
.\.venv\Scripts\python.exe main.py --game "D:\SteamLibrary\steamapps\common\Counter-Strike Global Offensive" --pack "D:\Packs\map_visual_effects.vpk" --map de_dust2 --weather snow --ground waxed_reflection --export "D:\Exports"
```

自由组合示例（夜景、湿地、加强雨、普通雪和普通闪电）

```powershell
.\.venv\Scripts\python.exe main.py --map de_mirage --light night_storm --surface wet --rain 2 --snow 1 --bolt 1 --ground waxed_reflection --export "D:\Exports"
```

`--light` 支持 day、rain、snow、night_storm、sand，`--surface` 支持 dry、wet、soaked、snow。使用 `--light sand` 选择按地图变化的扬沙或雾，使用 `--light rain --surface soaked --rain 1` 选择普通雨和全景湿润，使用 `--light night_storm --dynamic-shadows` 开启夜景动态投影。三个粒子参数分别使用 0、1、2。单独指定分层参数时，其余层默认为原始或关闭。也可用 `--weather sleet` 或 `--weather fx2.rain.wet.110` 指定起点，再用分层参数覆盖。未指定天气或分层参数时使用雪景预设。保留 `--ground` 作为反光选项，取值为 default、waxed_reflection、waxed_reflection_strong。

运行离线测试和构建便携版

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
.\.venv\Scripts\python.exe build.py
```

测试使用合成的微型目录和临时文件。构建脚本检查 EXE 内部目录并按文件清单生成 ZIP，输出在 `dist`。

## 许可

MapFX 自有代码按 MIT 许可发布。第三方依赖按各自许可提供，便携包内附相关声明。MIT 许可不覆盖游戏内容、工坊资源或生成结果中的第三方资产。
