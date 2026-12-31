# 第三方组件与素材声明

适用于 Qonic Player 1.0.0 Windows x64 的源码和构建依赖。项目原创部分采用 [GPL-3.0-or-later](COPYRIGHT.md)。源码树不附带运行库、编解码器程序或模型权重。各组件保留原有许可和署名。

## 下载 1.0.0 对应源码

[程序源码与构建脚本](https://github.com/CherryQ-aber/Qonic-Player/releases/download/v1.0.0/Qonic-Player-1.0.0-source.zip) · [第三方对应源码](https://github.com/CherryQ-aber/Qonic-Player/releases/download/v1.0.0/Qonic-Player-1.0.0-third-party-source.zip) · [校验值](https://github.com/CherryQ-aber/Qonic-Player/releases/download/v1.0.0/SHA256SUMS.txt)

第三方包包含 Qt、PySide、WebEngine、音频库、Mutagen 及两套 FFmpeg 等上游源包。解压后见 `README.md` 和 `SOURCES.tsv`。程序源码内的 [媒体构建脚本](scripts/release/media.py)、[编译配置](LICENSES/120.txt)、[源码索引](dependencies/source.json)及[运行库清单](dependencies/windows.json)与之配套使用。所有下载均无需登录。若源包无法取得，请通过[项目问题页](https://github.com/CherryQ-aber/Qonic-Player/issues)报告版本与文件名。

## 如何查找具体版本

[播放器依赖](LICENSES/129.txt)和[节奏引擎依赖](LICENSES/128.txt)列出了组件、版本、许可、来源和原声明路径。在[许可索引](LICENSES/INDEX.tsv)中查找相同路径，即可找到对应的原文副本和校验值。另有 [Python 随附组件](LICENSES/CPython-components.rst)和[安装工具许可](LICENSES/Inno-Setup-6.7.3.txt)。程序目录中的 `THIRD_PARTY_NOTICES.txt`、`licenses` 及各分发包自带的许可同样需要保留。

| 组件 | 版本及用途 | 许可与来源 |
| --- | --- | --- |
| CPython | 3.14.5，播放器与节奏推理运行环境 | [PSF 及相关授权](LICENSES/130.txt) · [Python 许可说明](https://docs.python.org/3.14/license.html) |
| Qt、PySide6、Shiboken6 | 6.12.1，界面、音频和图形 | 采用 LGPLv3 选项的动态库及绑定。[Qt 署名](LICENSES/126.txt) · [Qt for Python](https://doc.qt.io/qtforpython-6/licenses.html) |
| Qt WebEngine、Qt PDF | Python 分发 6.12.1.140，WebEngine 6.140.0，Chromium 基线 140.0.7339.264 | [Chromium、PDFium 等声明](LICENSES/119.txt) · [WebEngine 许可](https://doc.qt.io/qtwebengine/qtwebengine-licensing.html) |
| FFmpeg | Qt Multimedia 使用 9.0.2 共享库，另有按[固定输入](dependencies/media.json)构建的 8.1.1 FFmpeg 和 FFprobe，附[运行库声明](LICENSES/Media-runtime.txt) | 分别按实际构建的 LGPL 2.1+ 与 GPL 3.0+ 条件处理。[构建配置](LICENSES/120.txt) · [上游说明](https://ffmpeg.org/legal.html) |
| Mutagen | 1.48.1，标签、歌词和格式识别 | [GPL 2.0 或更新版本](LICENSES/147.txt) · [项目说明](https://mutagen.readthedocs.io/) |
| 音频分析 | SoundFile 0.14.0、libsndfile 1.2.2、python-soxr 1.2.0 及其他随附库 | [libsndfile](LICENSES/libsndfile-1.2.2.txt) · [soxr](LICENSES/049.txt) · 详见依赖表 |
| 节奏分析 | Beat This! 1.1.0、Final0 模型、PyTorch 2.15.0+cpu、torchaudio 2.11.1+cpu、madmom 的 DBN 代码 | [Beat This! 上游声明](https://github.com/CPJKU/beat_this#license) · [madmom](https://github.com/CPJKU/madmom/blob/27f032e8947204902c675e5e341a3faf5dc86dae/LICENSE) |
| 运行支持 | Visual C++ 运行库、Intel OpenMP 及各二进制依赖 | 适用各自许可。[Microsoft](https://learn.microsoft.com/en-us/visualstudio/releases/2026/redistribution) · [Intel](https://www.intel.com/content/www/us/en/developer/articles/license/end-user-license-agreement.html) |
| 安装程序 | Inno Setup 6.7.3 | Jordan Russell、Martijn Laan 及贡献者。[项目主页](https://jrsoftware.org/isinfo.php) |

## 许可权利与源码

独立节奏推理进程使用原样的 [Intel OpenMP](LICENSES/Intel-OpenMP.txt) 和[随附声明](LICENSES/Intel-third-party-programs.txt)。[GPLv3 第 7 条附加许可](LICENSES/Qonic-runtime.txt)仅适用于所列推理代码和两份指定 DLL。Qt WebEngine 6.140.0 的 ICU 声明按实际源包核对。

本程序使用 FFmpeg，并使用 GNU LGPL 第 3 版选项下的 Qt 库。允许按相应许可修改、替换、重链接 LGPL 组件，为调试这些修改可以进行必要的逆向工程。请在独立程序副本中使用兼容架构与 ABI 的库，保留自己的修改。自动更新会拒绝覆盖已改动的程序。

[LGPL 3.0](LICENSES/124.txt) · [LGPL 2.1](LICENSES/123.txt) · [GPL 3.0](LICENSES/122.txt) · [GPL 2.0](LICENSES/121.txt) · [MPL 2.0](LICENSES/125.txt) · [Qt 上游源包索引](LICENSES/127.txt)

[构建指南](BUILDING.md)说明如何验证[构建输入](dependencies/windows.json)及取得[依赖源码](dependencies/source.json)。Mutagen 1.48.1 可选择 GPL 第 3 版。分发本机生成的程序前，须按实际交付组件另行落实所有许可条件，包括对应源码、补丁和重建材料。上游项目链接仅作溯源。开源组件的许可不自动授予音乐内容、商标或编解码器专利的使用权。

## 模型与画面

- Beat This! 的作者包括 Francesco Foscarin、Jan Schlüter、Gerhard Widmer 等。项目按 MIT 发布代码和已公开的模型权重，另有训练资料使用说明。软件不提供训练音乐，也不包含 madmom 的预训练模型。
- 部分视觉效果参考 ppy 的 [osu!](docs/osu/LICENCE) 和 [osu!framework](docs/osu/framework-LICENCE)，保留各自 MIT 署名。
- 播放和界面使用程序绘制的图形、着色器及系统字体。部分场景使用生成式图像工具制作的美术素材。截图中的曲目、歌词和封面为演示资料。
- 独立扩展及第三方服务另有各自条款。导出或分享视频前，请自行确认音频、歌词、封面和画面的使用权限。

[返回首页](README.md)
