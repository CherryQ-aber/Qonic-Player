# Example Music

离线教学包，音乐源 ID 与扩展 ID 均为 `example.music.provider`。需要宿主 API v1 与 SDK 1.2.0。程序只导入 Python 标准库和 `qonic_extension_api`。三首虚构曲目对应独立的低电平正弦测试信号，每段 24 秒，首次播放请调低音量。没有网络、账号、文件扫描、平台收藏或音质切换。

## 从 SDK 根目录运行

开发者使用能导入上述 SDK 的 Python。在 Windows PowerShell 中可将 `python` 换成开发环境的解释器。文件名已存在时请换新名称。

```powershell
python -m qonic_ext validate examples/third_party/example_music
python -m qonic_ext build examples/third_party/example_music -o Example-Music-1.0.0.qonicext
python -m qonic_ext inspect Example-Music-1.0.0.qonicext
```

普通用户只需要播放器和包文件。打开扩展管理页，选择“从文件安装”或拖入包。代码包未签名，确认来源后勾选风险确认，再安装、启用。安装完成时仍未运行代码。启用后在音乐库选择 Example Music，搜索“晴空”或进入歌单“午后测试”，双击歌曲。查看沉浸频谱、同步文本和队列。主菜单的两个 Example Music 操作可查询本来源状态或模拟不可用。恢复后须主动点播。禁用后入口消失，既有队列保留。

## 改成自己的来源

复制示例，将 [manifest.json](manifest.json) 的 `id` 和 [plugin.py](src/example_music/plugin.py) 的 `OWNER` 改为自己的小写分段 ID。调整名称、作者、描述、图标、版本和数据，替换 `browse`、`check`、`resolve`。仅保留所需权限及能力依赖。`validate` 会比对源码清单，改动后 `build` 只在新包内重算文件摘要，用 `inspect` 校验新包。

详见 [Music Provider API v1](../../../docs/extensions/api/music.md)。本目录与正式内置扩展隔离，不随播放器自动安装。
