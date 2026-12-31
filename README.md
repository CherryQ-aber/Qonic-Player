<p align="center"><img src="images/qonic.png" alt="Qonic 图标" width="72"></p>

# Qonic Player

用熟悉的歌单听音乐，也能让每一拍在屏幕上动起来。

Cherry Q 开发的开源 Windows 音乐播放器。把本地文件夹整理成音乐库，在唱片、频谱与地平线之间切换，或将一首歌的可视化画面导出为视频。

[开始使用](docs/GUIDE.md) · [截图](docs/GALLERY.md) · [更新日志](CHANGELOG.md) · [隐私与备份](PRIVACY.md)

### Windows x64 · 1.0.0

[**下载安装器**](https://github.com/CherryQ-aber/Qonic-Player/releases/download/v1.0.0/QonicPlayer-1.0.0-Setup-x64.exe)　·　[**免安装 ZIP**](https://github.com/CherryQ-aber/Qonic-Player/releases/download/v1.0.0/QonicPlayer-1.0.0-win-x64.zip)　·　[SHA-256](https://github.com/CherryQ-aber/Qonic-Player/releases/download/v1.0.0/SHA256SUMS.txt)　·　[全部发行文件](https://github.com/CherryQ-aber/Qonic-Player/releases/tag/v1.0.0)

安装版支持快捷方式和文件关联。免安装版请完整解压，双击文件夹内的 `QonicPlayer.exe`。两种版本都自带运行环境，无需另装 Python、Qt 或 FFmpeg。

安装器未作 Windows 代码签名，系统可能提示未知发布者。请先核对随附的 SHA-256。GitHub 的「Code → Download ZIP」下载的是工程文件，需要自行构建。截图使用演示资料。

![Qonic Player 的主界面与播放控制](images/player.png)

## 获取与构建

- [1.0.0 程序源码](https://github.com/CherryQ-aber/Qonic-Player/releases/download/v1.0.0/Qonic-Player-1.0.0-source.zip) · [第三方对应源码](https://github.com/CherryQ-aber/Qonic-Player/releases/download/v1.0.0/Qonic-Player-1.0.0-third-party-source.zip) · [Windows x64 构建步骤](BUILDING.md) · [版本发布页](https://github.com/CherryQ-aber/Qonic-Player/releases)
- [扩展开发手册](docs/extensions/README.md) · [参与项目](CONTRIBUTING.md) · [报告问题](https://github.com/CherryQ-aber/Qonic-Player/issues)
- [GPL-3.0-or-later](LICENSE) · [许可范围与版权](COPYRIGHT.md) · [第三方组件与素材](THIRD_PARTY_NOTICES.md)

自行构建时使用 Windows 11 x64、CPython 3.14.5 x64 和 Visual Studio C++ 工具。脚本会核对并准备 Qt 6.12.1、两套音视频组件和节奏引擎。无需配置签发密钥。构建后保留整个程序目录，双击 `QonicPlayer.exe`。推荐在独立测试账户试用。

第一次听歌时，打开「音乐库」，点击「添加音乐文件夹」。扫描后按曲名、专辑或艺术家查找歌曲。也可以直接把本地音频拖入播放器。

## 从音乐库到沉浸画面

![柔边玻璃外观的本地音乐库](images/library.png)

在文件夹和歌单里整理收藏，用歌词跟唱。切回播放页，选择喜欢的主题和背景。频谱跟随声音起伏，节奏分析驱动场景变化。工作时可以切到迷你播放器，或把窗口收进托盘。

| 唱片与核心频谱 | 地平线 |
| --- | --- |
| ![唱片与环形频谱](images/core.png) | ![地平线](images/horizon.png) |

**录制视频**　从左上角 Qonic 菜单打开「后台录制视频」，选择本地歌曲、主题、输出位置和录制长度，导出 1080p、60 FPS 的 MP4。分享前请确认音频、歌词、封面及其他素材的使用权。

**安装扩展**　在「扩展管理」选择「从文件安装」，也可以拖入 `.qonicext`。请先核实发布者、权限和风险，确认安装后再决定是否启用。第三方扩展能以当前用户权限执行代码，签名不能保证代码安全。参阅[扩展安装和恢复](docs/GUIDE.md#扩展)。

## 更新、数据与反馈

打开「关于 Qonic」即可检查更新，也可以关闭默认的自动检查。播放器会验证更新清单签名和完整包摘要，下载可暂停，安装前需要你确认。独立扩展由你单独更新。

Windows 桌面构建共用 `%LOCALAPPDATA%\CherryQ Studio\Qonic Player Desktop`。完全退出播放器和托盘后再备份整个目录，同时单独备份原始音乐和导出视频。卸载安装版默认保留个人档案。

- [常见问题与恢复步骤](docs/GUIDE.md#常见问题)
- [反馈问题](https://github.com/CherryQ-aber/Qonic-Player/issues/new/choose)　公开反馈前请移除本机路径、私人歌单和账号信息。
- [隐私说明](PRIVACY.md) · [第三方组件、许可与素材声明](THIRD_PARTY_NOTICES.md)

© Cherry Q。第三方组件及作品归各自权利人所有。平台名称仅用于辨识来源。使用扩展、访问外部服务或分享录制内容时，请遵守适用的许可及服务规则。
