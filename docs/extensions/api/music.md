# Music Provider API v1

宿主 API v1，最低 SDK 1.2.0。开发者提供有来源的目录、资格判断和音频。用户选择是否安装、启用和点播。宿主保留音乐库、队列、设备、暂停、定位、同步歌词、频谱、可视化和唯一的 Qt 播放链路。

## 先运行 Example Music

示例使用虚构内容，无需登录、联网、播放器源码、开发模式或官方登记。[目录与说明](../../../examples/third_party/example_music/README.md) · [清单](../../../examples/third_party/example_music/manifest.json) · [完整入口](../../../examples/third_party/example_music/src/example_music/plugin.py) · [字段签名](../SDK_REFERENCE.md)

在包含 `qonic_extension_api`、`qonic_ext` 和 `examples` 的 SDK 根目录运行。仅开发者需要 Python，输出放在示例外并使用新文件名。

```powershell
python -m qonic_ext validate examples/third_party/example_music
python -m qonic_ext build examples/third_party/example_music -o Example-Music-1.0.0.qonicext
python -m qonic_ext inspect Example-Music-1.0.0.qonicext
```

1. 普通模式打开扩展管理，选择“从文件安装”或拖入 `.qonicext`。核对来源、作者声明和权限。示例未签名，只有在信任代码时才勾选确认。安装后保持停用，此时音乐库没有该来源。启用后再打开音乐库。
2. 只有一个外部来源时用右侧切换，多来源时点“音乐源”选择 Example Music。打开歌单“午后测试”，双击“晴空标记”。先调低音量。检查同步文本、播放队列、暂停、定位、切歌和沉浸模式。也可在全局搜索中先选择 Example Music，再输入“探针”提交。
3. 主菜单可查看该来源播放状态、模拟不可用或恢复。恢复后主动点播。禁用时确认入口消失，卸载按需保留存档。需要救援时使用[恢复启动](../LIFECYCLE.md)。
4. 制作自己的包时复制示例到自己的工程，修改 ID、名称、作者、图标、说明和版本，保持 `OWNER` 与清单 ID 完全一致。替换数据和下方三个回调，删掉不需要的权限、依赖和菜单。`validate` 核对源码摘要，改动后 `build` 会在包内更新摘要，`inspect` 再核对新包。详见[打包、更新与签名](../QONICEXT.md)。

## 权限和注册

`manifestVersion` 和 `apiVersion` 均为 1。`minSdkVersion` 至少为 `1.2.0`，`capabilities` 明列全部需要的权限及前置项。可用 `capabilityDependencies` 写各项下限和可选性。检查 `ctx.capabilities.granted` 与 `ctx.capabilities.allows`，使用具体操作名预检本次调用。可选能力未获准时连同旗标和回调一起移除。

| 能力 | 前置 | 何时使用 |
|---|---|---|
| `music.sources.v1` | 无 | 查询自身登记、切换状态、撤销。实际登记还需目录权限 |
| `music.catalog.v1` | sources | 必需。类型、名称、关联、时长、录音版本随目录返回 |
| `music.search.v1` | catalog | 可选。向当前来源提交搜索文本和分页 |
| `music.playback.v1` | catalog | 可选。交接音频，含资格回调，可按支持情况声明定位 |
| `music.metadata.v1` | playback | 可选。同步文本与封面分别声明，随本次资源提供 |
| `runtime.v1` | 内建，勿写入权限 | `ctx.runtime_available("qt.webengine")` 预检当前 Windows 布局的 WebEngine Core、Widgets、辅助进程与基础资源包。未知或缺失返回 False，隐藏依赖入口。预检不启动浏览器，不保证运行初始化成功 |

以下是可直接替换示例登记逻辑的片段。只有搜索和播放时，将类型保留为默认的 `("track",)`，移除不支持的能力。仅做目录时不传 `check`、`resolve`，保留 `playback=False`。

```python
from qonic_extension_api import MusicSource

def connect_source(ctx, owner, browse, check, resolve):
    if not ctx.capabilities.allows("music.catalog.v1", "register_music_source"):
        return None
    play = ctx.capabilities.allows("music.playback.v1")
    source = MusicSource(owner, search=ctx.capabilities.allows("music.search.v1"), playback=play)
    return ctx.register_music_source(source, browse, check=check if play else None,
                                     resolve=resolve if play else None)
```

- 每次激活最多登记一个来源，`MusicSource.source_id` 必须等于本包小写分段 ID。`local`、内置平台 ID、其他包 ID 和 `qonic.*` 均不可占用。显示名、图标与版本来自已核验的清单。图标不符合安全子集时使用宿主图标。重名时核对来源 ID。
- 在 `register` 或 `activate` 的控制操作中登记并保存返回的 `Release`。激活完成后才会发布。`ctx.music_source()` 返回本次声明副本或 None。`ctx.set_music_available(False)` 使旧请求和实例资格失效，恢复时传 True。`ctx.music_playback_state()` 需要已登记的播放能力，返回本来源的 `playing`、`paused`、`loading`、`buffering`、`stopped`、`error` 之一，无本来源活动播放时为 `idle`。不能借此查看其他来源的曲目。
- `kinds` 是无重复元组，必含 `track`，可加 `album`、`artist` 和 `playlist`。`search`、`playback`、`seek`、`lyrics`、`artwork` 默认关闭。`available` 默认开启。目录可用不代表某首歌一定可播。未声明的功能不应出现在界面上。

## 返回目录和搜索结果

`MusicBrowse` 即 `browse(query, cancelled)`。`MusicQuery` 带 `kind`、`text`、`offset`、`limit`、`parent_kind` 和 `parent_id`。空文本表示浏览，只有搜索功能时可返回空目录。非空搜索词最多 96 字符，仅发送给用户选择的来源。父项为空时列顶层。收到指定歌单、歌手、专辑时，用其本地 ID 返回相应成员。先筛选、稳定排序，再按零起点 offset 取 limit 条。目前每页 12 条，起点最多 10000，请使用请求中的实际数值。

返回 `MusicPage(items=tuple(rows), more=..., total=...)`。`more` 必须为 bool，True 时须满页。`total` 可省略，给出时须是 0 至 1000 万的整数，且与偏移、返回数、后续页一致。同一页不能重复 ID，不支持跨来源跳转。

| MusicEntry 字段 | 填法 |
|---|---|
| `kind`、`item_id`、`title` | 类型与请求相同。ID 为 1 至 128 位 ASCII 字母、数字、下划线或连字符，保留 `private` 和 `playlist`。标题必填。可见文本最多 160 字符，纯文本，拒绝控制字符和尖括号 |
| `artist`、`album`、`artist_id`、`album_id` | 名称可空。仅当声明相应类型时才填关联 ID。只展示名称无需提供 ID |
| `seconds`、`count` | 整数，分别为 0 至 86400 秒和 0 至 1000 万项。可播曲目时长必须大于 0 |
| `version`、`pcm_sha256` | 每首歌必须给出稳定的录音版本，限 1 至 48 位 ASCII 字母、数字、下划线或连字符。可播时给出原始 PCM 的 64 位小写十六进制摘要，只读目录的曲目留空摘要。非歌曲两项均空 |

来源 ID、类型、来源内 ID 共同标识目录对象。歌曲再绑定版本和摘要形成队列录音身份。相同标题或数字 ID 不可跨来源合并。重新录制、剪辑或改变音频格式要换版本。解析结果只属于该次请求、登记和播放代次，宿主管理内部资源票据。

## 交接播放、歌词和封面

1. `MusicCheck` 即 `check(recording, cancelled)`。核对 `MusicRecording` 中的 `source_id`、`item_id`、`version` 和 `pcm_sha256`，以及当前是否允许播放。仅明确返回 True 放行。解析前后及播放期间均会检查，当前定期检查间隔约 15 秒。不得将检查当成计费或写入操作。
2. `MusicResolve` 即 `resolve(recording, cancelled)`。返回 `MusicAudio(recording, pcm, sample_rate, channels, lyrics=..., cover_png=...)`。无法提供时返回 None。回传原录音身份。`pcm` 为非空、逐帧交织的有符号 16 位小端 bytes，单声道或双声道，最多 8 MiB。采样率仅支持 8000、16000、22050、24000、32000、44100 或 48000 Hz。实际时长与目录最多相差 0.5 秒。计算摘要时不含 WAV 文件头。宿主自行封装，在现有 Qt 链路解码。
3. 声明 `lyrics` 后可交接最多 64000 字符的 LRC 纯文本，无尖括号。至少两个不同的非空时间点，避免超过曲长加 2 秒。声明 `artwork` 后可交接最多 256 KiB、宽高各不超过 512 的静态 PNG。建议使用仅含 IHDR、IDAT、IEND 的标准 PNG。两项缺省为空。宿主负责编排、同步、显示与失效清理。
4. 当前公用交接适合短音频及验证。没有第三方直连 URL、任意文件路径、流式分段、资源续期、整曲分析或任意编解码输入。实时频谱走播放器解码输出。原有平台适配器的分段缓冲与分析许可独立生效。不能使用普通扩展服务传递音频、请求头或可重复使用的私有地址。

## 取消、失败与退出

- 目录、检查和解析在工作线程执行。每次登记最多同时执行两个回调，可并行或重复。回调使用不可变值，禁止访问 Qt 和控制端口。回调按只读请求执行，不能借服务指令做写入。将 `cancelled` 当作无参函数，在阻塞前后、分页和生成音频期间检查，及时退出。为自身 I/O 设置更短的超时，使用 `finally` 释放资源。
- 当前单次回调预算依次为 15、10、25 秒。一次点播总预算约 30 秒，包含排队和交接，不能把各项相加。超时、快速切歌、切换来源或撤销可能更早取消，迟到结果不再生效。异常只投影通用错误。服务不可用时可主动降级，恢复后由用户重新发起操作。
- `deactivate` 和 `shutdown` 中幂等调用 Release，停止自建任务，撤销订阅，关闭句柄并清除临时数据。禁用、卸载、升级和失败回滚都会撤销登记。宿主先撤销请求资格。若回调超过短暂的清理等待期，宿主标记需重启，并把实例清理推迟至回调退出。宿主停止失效来源的活动播放并保留当前队列的公开行。本地播放不受影响。重新启用后只有原始来源、版本、字节和资格通过复核才可重播。不会自动改播同名歌曲。
- `SOURCE_CONFLICT` 检查 ID 和重复登记。`SOURCE_INVALID` 检查种类、布尔声明、回调和定位等依赖。`PERMISSION_DENIED` 检查清单、授权和线程。`STALE_GENERATION` 放弃旧引用。目录或音频无效时先核对分页、类型、摘要、时长和元数据权限。

## 互通和安全

音乐回调仅供宿主按当前登记调用，不会在普通服务列表中发布。若要提供额外的公开业务事实，需按[服务契约](services.md)另行声明、授权并限制字段。不得交出媒体、凭据、会话、私人标识和可重放资源。通用收藏与平台红心分开。

安装信任、宿主能力和平台账号授权相互独立。Python 和 QML 与播放器同进程，SDK 检查不能提供操作系统沙箱，宿主无法强制终止卡死的第三方代码或隔离所有文件、网络及内存访问。请只启用可信包。禁止要求用户运行安装脚本、加载包内原生库或修改播放器环境。

账号、音质、推荐与写入仍是[普通 SDK 的候选能力](../proposals/music.md)。运行组件检查不赋予账号、网络或安装组件的权限。

## 短音频和受控长资源的区别

| 用途 | 提供方交接 | 播放器负责 | 独立作者可用 |
|---|---|---|---|
| 短音频 | `MusicAudio` 一次返回已核验的 PCM 和可选同步资料 | 上述 8 MiB 上限、摘要、时长、实例、在播复核 | 是 |
| 分段长音频 | 受保护适配器解析录音，提供本次授权下可取消的区间读取和复核 | 格式、定位、超时、缓冲、租约、撤销和解码 | 否 |
| 队列中的长期引用 | 来源、条目、版本与录音证据 | 保留可公开显示的行。重新点播时重新解析并比对 | 普通包通过 `MusicRecording` 提供身份，不能取得私有资源句柄 |

以下描述宿主的生命周期，不能作为 SDK 方法调用。

1. 点播时，宿主核对当前登记实例、音源归属和录音。受保护适配器独立检查账号、版本和资格。只有有效的资源才能交给同一个 Qt 后端。歌曲 ID、录音版本、一次媒体授权和一次播放实例各自独立。
2. 宿主按需读取、定位和复核。当前页为 256 KiB，受控缓冲最多保留 48 MiB，超限切换至 8 MiB 滑窗。分析需要额外资格、完整性与预算，不能由播放权限推导。不会经服务或事件分发媒体。
3. 切歌、换号、超时、资格失效或来源撤销时使旧请求失效，关闭对应资源。断流和过期只允许在原录音约束下按策略重取。并行来源各自持有登记与取消信号。撤销 A 不应打断本地或 B 的播放。恢复后需重新点播，旧结果不能复用。
4. 网络来源可能需要会话、续租、限流、媒体保护和独立分析权。通用 SDK 暂未提供长音频、私人地址、密码、浏览器会话或平台编辑接口。自建服务器或电台等后续方案需另审资源预算、授权与运行隔离。

## 历史来源、账号与升级

普通包的 `source_id` 必须等于自己的非保留扩展 ID。历史 `netease` 只可能由宿主验证过的 `qonic.netease` 绑定。第一方指 Qonic 维护接入实现，不表示平台授权或认证。自签、复制名称或添加清单字段均不能获得该绑定。运行组件预检参见上表。缺失时本地库和其他来源仍可用。

平台专属界面只在其来源启用后接入。账号状态只向对应界面提供必要信息，普通服务不返回 Cookie、令牌、私有链接或编辑能力。登录、沿用旧登录、真实编辑和可选诊断分别由用户决定。音乐足迹仅使用获准的活动摘要，通用收藏不能触发平台写入。

从文件安装与启用分开。更新保持来源、扩展 ID 与发布者连续，递增版本并重新确认新增权限。第一方可使用宿主指定的发布者签名独立升级，用户自签仍按第三方处理。检查失败保留旧版。已加载的代码按提示重启再启用。详见[版本连续性](../QONICEXT.md)。

卸载默认保留普通存档，按[存储规则](storage.md)另行清除。受保护来源的凭据独立管理，主动停用该扩展或卸载时清理。重新安装不会重放历史写入。恢复启动跳过第三方及此类可选接入。启用任意同进程代码前请检查其可信度。
