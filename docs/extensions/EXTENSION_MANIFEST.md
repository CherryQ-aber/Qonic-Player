# 清单怎么写

[手册](README.md) · [第三方完整清单](../../examples/third_party/pulse_counter/manifest.json) · [文件格式 v1](QONICEXT.md)

## 先写最小包

从模板复制整份清单。Manifest 位于包根的 `manifest.json`，UTF-8 无 BOM，最多 256 KiB。只接受一个对象。拒绝重复键、未知字段以及用数字代替布尔值。以下字段必填。

| 字段 | 值和限制 |
|---|---|
| `manifestVersion`、`apiVersion` | 两者当前都写整数 1。API 的语法范围为 1 至 65535，兼容性另行判断 |
| `id` | 稳定且唯一，例如 `studio.greeting`。至少两个以点分隔的段，单段匹配 `[a-z][a-z0-9_-]{0,30}`，总长不超过 96。避开设备名与宿主保留文件名。qonic.* 保留给官方。独立作者宜用自有域名逆序或稳定团队前缀，避免与其他作者共享 ID |
| `name`、`displayName`、`description` | 内部名、默认显示名和描述，分别最多 96、64、360 字符。非空、可打印，无首尾空格和尖括号 |
| `category`、`icon` | 分类为 tools、personal、visual、experimental 之一。图标为已列入 files 的 resources 下的 SVG 或 PNG，图标预算 64 KiB |
| `version`、`minHostVersion` | 包版本、最低播放器版本。每个版本为三段十进制，每段 1 至 7 位，除单独的 0 外无前导零 |
| `entry` | 入口 `包.模块` 对应 src 下一级包和一个模块，导出无参 `create()`。包名 2 至 64 字符、模块名 1 至 63 字符，以小写字母开头，余下为小写字母、数字或下划线。包内用相对导入 |
| `capabilities` | 0 至 32 个不同的权限名，包含[全部传递依赖](capabilities.json)。内建能力无需写入，planned 名字不能写入 |
| `activation`、`enabledByDefault` | 只含 onPlayerReady 或 onDemand 之一的数组。默认启用严格为 false |
| `dependencies`、`optionalDependencies` | 两个数组各最多 32 项，空数组也需保留。包 ID 字符串默认最低 0.0.0，或使用只含 id 与 minVersion 的对象。禁止自依赖及跨列表重复 |
| `files` | 1 至 512 个从路径到 SHA-256 小写十六进制摘要的映射，按原始字节计算。程序包各级 `__init__.py`、入口、图标和全部引用资源必须在内。官方清单由内置摘要固定，第三方由 integrity.json 关联，安装后由本机授权记录绑定 |

路径用正斜线，共 2 至 10 段，最多 180 字符。每段最多 80 字符，只含 ASCII 字母、数字、点、连字符、下划线，首字符为字母、数字或下划线，不以点结尾。禁止大小写冲突、设备名、路径回退、绝对路径、文件与目录重名、模块与包重名、链接及重解析点。src 只能含本入口包下的 Python 文件。resources 只收 svg、png、json、qml、txt、qsb。禁止夹带缓存、测试和脚本目录。单文件最多 16 MiB，清单列出的载荷总计最多 64 MiB。

## 作者声明和可选字段

`author` 是新增的顶层字符串，外部第三方包必填，早期包及已登记官方原件可省略。上限 64 个字符，与名称相同的字符规则。禁止使用 Qonic、Qonic Player、Qonic 官方、Qonic Player 官方或 CherryQ Studio 冒充官方作者。显示值不能改变身份判定。外部包的入口与图标预览限制见[容器规范](QONICEXT.md)。不在清单中嵌入身份标志、签名或私钥。

| 可选字段 | 格式与行为 |
|---|---|
| `locales` | 至多 32 个语言变体。每个语言标签下同时写 displayName 和 description。按完整标签、主语言、默认文本回退。管理页当前读取默认文案 |
| `minSdkVersion` | 最低 SDK，使用扩展字段、control.refresh 或可靠交付助手须显式声明至少 `1.1.0`。使用 music 权限时至少 `1.2.0`。旧清单省略时按 1.0.0 兼容。旧宿主遇到未知字段会拒绝 |
| `capabilityDependencies` | 最多 32 个只含 id、minVersion、optional 的对象。optional 是必填布尔。必须同时满足目标权限与端口条件才能调用 |
| `providedServices` | 每包最多 8 个服务。每项精确包含 id、version、queries、commands、events。空组用空对象。权限为 `services.provide`，有事件再加 `events.publish` |
| `serviceDependencies` | 最多 32 项。每项精确包含 id、minVersion、optional、queries、commands、events。最后三项是所需的操作名数组，空组用空数组。权限为 `services.use`，订阅事件另加 `events.subscribe` |
| `protectedSource` | 仅供宿主登记的第一方历史音乐源。`apiVersion` 固定为 1，`id` 是既有来源 ID，`runtime` 是运行组件列表，`permissions` 是独立私有用途列表。宿主另核对所有者、原包或指定签名、工厂声明与授权。普通包必须省略，不能把其私有用途加入 `capabilities` |

### 一份可对照修改的服务

例如，提供方的 `learn.counter.v1` 属于 `learn.counter`，版本 `1.0.0`。客户端只写它需要的 read、add 和 changed，且显式选择 optional。两个清单都必须声明相应权限。

- 服务 ID 以提供者完整 ID 和一个点开头，允许额外命名段，结尾为 `.v主版本`。主版本为正数，和 service version 或 minVersion 一致。服务 ID 至少三段，段格式同包 ID，总长最多 128。一个包不能同时提供及消费同一个服务 ID。
- 每组最多 16 个操作，三组总共 1 至 32 个，同一服务内不跨组重名。消费方可仅声明发现而不列操作。每个查询、指令只含 input 和 output 两个字段映射。事件直接写字段映射。每份映射 0 至 16 个必填字段，空输入写空对象。
- 操作名、字段名和枚举值匹配 `[a-z][a-z0-9_]{0,31}`。SDK 1.0 的类型只收 `bool`、`int` 或 1 至 16 个不同枚举字的数组。int 不接受布尔，绝对值最多 9007199254740991。阻止凭据、私有路径、账号、音频等敏感词。禁止自定义编码绕过隐私约束。没有自由文本、二进制或嵌套结构。
- 同大版本不能改变已发布操作的模式、类型或语义。新增独立操作可提升小版本。破坏性调整使用新的主版本 ID。

## SDK 1.2 的音乐源

沿用同一份清单。`music.sources.v1`、`music.catalog.v1` 为一组，`music.search.v1` 和 `music.playback.v1` 均依赖目录，`music.metadata.v1` 依赖播放。具体可用类型、回调与定位等由[运行时登记](api/music.md)提交。`runtime.v1` 为内建查询，不能加入权限。不可加入账号、音质、推荐和写入等提案。参见[示例](../../examples/third_party/example_music/manifest.json)。

## SDK 1.1 的专用字段

以下是新增 kind 字符串，无自由文本转义通道。

| kind | 类型和合法范围 |
|---|---|
| business_key | 32 位小写十六进制 str，业务协议另保留全零哨兵 |
| fingerprint | 64 位小写十六进制 str，只比较审核过的业务内容 |
| reference | 2 到 4 段，以点分隔，每段匹配 `[a-z][a-z0-9_]{0,23}` |
| offset、limit | 严格 int，不收 bool。分别为 0 到 100000、1 到 32 |
| display_page | 仅查询 output 可声明一项，值为 0 到 32 个 [DisplayItem](api/reader.md) 组成的 tuple。禁止作为输入、指令结果和事件字段 |

由 SDK 和宿主双重检查实际值。别把路径、令牌、账号、地址、任意文本转为整数、摘要、业务 ID 或引用名。新增 kind 要先做版本和相容性评审，不能擅自放宽一个已发布的类型。

声明只写数据，代码通过[服务表](api/services.md)显式登记。没有按任意方法名反射执行的路径。文件摘要更新见[打包工具](QONICEXT.md)，依赖恢复见[解析规则](api/dependencies.md)。
