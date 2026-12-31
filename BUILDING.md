# 从源码构建 Qonic Player 1.0.0

下面的命令在 Windows x64 的 PowerShell 中执行。它们生成本机可运行的开发版本。无需仓库访问权、账号或发布私钥，构建媒体工具需要 Git for Windows 的 Bash。构建脚本不签发更新，也不会上传文件。本快照对应 1.0.0 正式版。构建包含外部取得的运行库，分发成品前须履行[第三方条款](THIRD_PARTY_NOTICES.md)。

## 1　准备工具

把源码完整解压到本地可写的短路径。建议根目录不超过 60 个字符，至少预留 12 GB 可用空间，安装工具的空间另计。不要使用目录联接、网络盘或其他项目的环境。

| 工具 | 用途 |
| --- | --- |
| [CPython 3.14.5](https://www.python.org/downloads/release/python-3145/) 普通 x64 版 | 创建本地虚拟环境，使用含 pip 的安装。选择标准 GIL 构建 |
| [Visual Studio 2026](https://visualstudio.microsoft.com/downloads/) 或相应 Build Tools | 安装 C++ 桌面开发、x64 MSVC、Windows SDK 及 VC145 **14.52.37025** x64 CRT。编译 C 启动器、资源与 madmom |
| [Inno Setup 6.7.3](https://jrsoftware.org/isdl.php) | 只在需要生成安装器时安装 |
| 显卡驱动、可用的音频设备 | 建议 Windows 11 x64 与 Direct3D 11。生成着色器时可使用 Windows SDK 中的 fxc.exe |

默认查找 Community 的 `vcvars64.bat` 和上述版本的 `Microsoft.VC145.CRT` 目录。其他布局可设置 `$env:QONIC_VCVARS` 为批处理文件的完整路径，`$env:QONIC_BUILD_CRT` 为含 x64 DLL 的目录，`$env:QONIC_ISCC` 为 `ISCC.exe` 的完整路径。准备依赖前须让 Python 亦能发现已安装的 MSVC，可在 x64 Native Tools 环境内打开 PowerShell。

在源码根目录检查未改动的快照。`SOURCE_FILES.sha256` 覆盖它本身以外的文件。来源真实性需要另外核实。

```powershell
Get-Content -LiteralPath .\SOURCE_FILES.sha256 | ForEach-Object {
    $expected, $name = $_ -split '  ', 2
    if ((Get-FileHash -LiteralPath $name -Algorithm SHA256 -ErrorAction Stop).Hash -ne $expected) {
        throw "文件不一致 $name"
    }
}
py -3.14 -c "import sys, struct; print(sys.version, struct.calcsize('P') * 8)"
py -3.14 -m venv .venv
```

如果使用别的 Python 启动器，将 `py -3.14` 换成上述版本的 `python.exe`。使用新的虚拟环境，避免其他分发混入构建。

## 2　获取依赖

安装 Git for Windows。默认取其 `usr/bin` 目录，其他位置用 `QONIC_GIT_USR_BIN` 指定。额外的 [媒体输入](dependencies/media.json)锁定 22 个编译工具包和 4 个源码包。`fetch` 仅在专用临时目录内构建 FFmpeg、FFprobe、x264、zlib 和 NV 编码头文件。可用 `QONIC_MEDIA_WORK` 指定尚不存在的短英文无空格目录，默认 `build/media-src`。日志在该目录的 `build.log`。保留 VS x64 Redist 下同级的 CRT、CXXAMP 和 OpenMP 原件。原环境内的轮包不改动。

```powershell
.\.venv\Scripts\python.exe -B -X utf8 -m scripts.release.fetch
.\.venv\Scripts\python.exe -B -X utf8 -m pytest -q
```

首次需要网络。[下载锁](dependencies/windows.json)逐项记录 60 个轮包和 6 个其他输入（含 Intel NuGet 原包）的公开地址及 SHA-256。默认缓存为 `build/downloads`。可先加 `--download-only`，将校验后的缓存拷到另一台机器，再用 `--offline --cache "完整缓存目录"` 代替联网准备。仅使用可信目录。下载失败可重试，摘要变化时停止并核实上游版本，保留旧缓存以便比较。

- 包括 CPython 嵌入式运行库、Qt for Python 6.12.1、FFmpeg、CPU 版 PyTorch、Beat This! 和 Final0。使用下载锁离线安装轮包，编译固定版本的 madmom 代码。只取模型子模块的初始化文件和许可，不取其训练权重。
- `scripts/release/pins.json` 独立约束最终使用的分发文件和 CRT。madmom 的本机编译结果按已验证的源码重新记录摘要。`player` 和 `engine` 使用各自的嵌入式运行环境及搜索路径。
- [依赖来源](dependencies/source.json)提供分发源码索引。`.\.venv\Scripts\python.exe -B -m scripts.release.sources` 可以列出条目，追加 `mutagen==1.48.1` 等精确名称可下载并校验有摘要的源码包。该命令不运行这些源码。Qt 的单独索引见 [LICENSES/127.txt](LICENSES/127.txt)。

## 3　构建与运行

```powershell
$env:QONIC_BUILD_UNATTENDED = '1'
.\Build_Qonic_Release.bat
```

如果当前盘空间不足，可在运行前将 `$env:QONIC_BUILD_OUTPUT` 设置为另一块本地磁盘上已存在的空文件夹绝对路径。环境、依赖及其缓存仍在源码目录。输出根下的 `build` 和 `dist` 专供本次构建使用。

脚本编译启动器及更新与恢复入口，生成图标，校验 QML 和着色器，运行隔离启动检查，读取归档中每个文件并与清单比较。记录终端显示的 `Receipt` 和输出目录。相同输入不会覆盖已有输出。重复验证可选一个新的空输出根目录。

| 输出 | 用途 |
| --- | --- |
| `dist/Qonic-1.0.0-Desktop-<标识>/Qonic Player/QonicPlayer.exe` | 本地运行，必须保留整个程序目录 |
| 同目录的 `QonicRecovery.exe`、`QonicUpdater.exe` | 恢复启动和更新辅助程序。后者由播放器调用 |
| `QonicPlayer-1.0.0-win-x64.zip`、`SHA256SUMS.txt` | 开发构建及其文件校验表 |
| `inventory.json`、`update.unsigned.json` | 组件统计与未签名的更新草稿。清单草稿只用于本机检查 |

**首次试运行建议使用独立 Windows 测试用户。** 直接双击会使用当前用户的桌面档案。可先用下面的方式运行隔离的启动检查，把参数换成实际路径。

```powershell
$folder = Read-Host '粘贴包含 SHA256SUMS.txt 的构建目录完整路径'
$app = Join-Path $folder 'Qonic Player'
.\.venv\Scripts\python.exe -B -X utf8 -c "from pathlib import Path; import sys,tempfile; from scripts.release.offline import preflight; scratch=tempfile.TemporaryDirectory(); preflight(Path(sys.argv[1]).resolve(), Path(scratch.name)/'check'); print('OK')" $app
```

在测试账户打开播放器，用两段自有短音频验证导入、播放、暂停、定位、切换和主题。需要验证扩展时，按[开发手册](docs/extensions/README.md)打包示例。出错时先看本次构建输出的 `build/p-*/preflight`。报告问题前清除个人资料。

## 4　可选安装器与修改

```powershell
$receipt = Read-Host '粘贴上一步输出的 Receipt 值'
.\Build_Qonic_Installer.bat $folder --receipt $receipt
```

保持同一输出根及源文件。脚本验证收据、程序与 ZIP，生成安装向导资源，使用 `scripts/release/setup` 中的脚本构建 `QonicPlayer-1.0.0-Setup-x64.exe`。无需运行安装器即可验证编译。测试安装会写入当前用户的程序登记和快捷方式，请用独立测试账户。

修改 QML 后重新构建即可。着色器源码、共享 GLSL 和 QSB 都位于 `qml/shaders`。变更着色器时，在开发副本运行 `.\.venv\Scripts\python.exe -B -m scripts.build_visual_shaders`，检查生成文件和清单，再运行测试。纹理索引在 [dependencies/artwork.json](dependencies/artwork.json)。桌面标识来自源文件摘要。编译器、构建环境和时间会影响二进制，开发构建不具有官方签发身份。

项目入口为 `main.py`。播放和音乐库见 `qonic_player/playback` 与 `qonic_player/library`，节奏服务见 `qonic_player/app/services/rhythm_phase12`，扩展管理与运行见 `qonic_player/extension_host`，更新校验与回滚见 `qonic_player/updates`。更新采用独立发布者信任配置，官方客户端仅信任独立发行库 1519488025 与桌面公钥 SHA-256 指纹 `fc6a0998d7aeaf0b1c1098c0adf6150ac67126826dbfc9f47133d6d19a287dec`。构建时只需要公开的信任配置。自编译包没有发布者签名，使用原配置将只接收官方后续版本。如需离线开发版本，将 `qonic_player/updates/trust.py` 的 `REPOSITORY_ID` 和 `PUBLISHER` 均改为 `None`，构建时加 `--candidate`。修改版应使用自己的分发身份，不得冒用官方来源。
