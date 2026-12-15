# CS2 MapFX

用于 Windows 的 CS2 地图特效工具。选一张地图、一种天气和一档地面反光，生成独立的本地资源目录。可用于离线场景和 Demo 回放预览。

[下载 Windows x64 便携版](https://github.com/LiTA8341/CS2-MapFX/releases/tag/v0.1.0) · [MIT 许可](LICENSE)

**启动器和仓库均不附带地图、模型、材质、粒子或贴图。** 需要自行安装 CS2 并另行取得兼容的 Map Visual Effects Pack。仅下载启动器无法生成效果。

## 使用

1. 解压整个 ZIP，运行 `MapFX.exe`。无需单独安装 Python。
2. 程序会在 Steam 库中查找 CS2 及兼容的工坊包。也可以手动选择 CS2 安装目录，再选择 `map_visual_effects.vpk` 或工坊的 `*_dir.vpk`。分卷文件应保留在原目录。
3. 选择地图、天气和地面材质。**导出到文件夹** 会在所选位置新建一个目录，不会启动游戏。请使用游戏目录以外的位置，并为每个组合预留约 1 GB 空间。
4. 如需尝试 **离线启动**，先退出 CS2 和第三方对战平台。Demo 可留空，也可选择与地图匹配的本地 `.dem` 文件。预览会把 Demo 复制到临时目录，需要额外的磁盘空间。

| 选项 | 可选内容 |
| --- | --- |
| 地图 | Dust II、Mirage、Inferno、Ancient、Anubis、Nuke、Cache |
| 天气 | 原始天气、下雨、下雪积雪、夜间暴雨闪电、暴雨、暴风雨、雨夹雪、暴风雪、雷暴雨雪 |
| 地面 | 原始地面、打蜡反光、加强反光 |

### 预览版限制

- v0.1.0 只接受 SHA-256 为 `5f1a93b60a4a1a024b8a08bf7ce8adc9cb3468209262beac08ebc028d4bf7aee` 的资源包。工坊外层可包含 `materials/map_visual_effects.vpk`。不需要登录本工具，也不会自动订阅或下载资源。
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

运行离线测试和构建便携版

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
.\.venv\Scripts\python.exe build.py
```

测试使用合成的微型目录和临时文件。构建脚本检查 EXE 内部目录并按文件清单生成 ZIP，输出在 `dist`。

## 许可

MapFX 自有代码按 MIT 许可发布。第三方依赖按各自许可提供，便携包内附相关声明。MIT 许可不覆盖游戏内容、工坊资源或生成结果中的第三方资产。
