# 从零制作并分发一个 .qonicext

面向独立作者。无需开发者账号、申请资格、官方登记、联网或付费。普通用户只需要支持扩展包 v1 的播放器。开发工具使用 Python 3.11 或更高版本的标准库。发布者签名可选，当前签名与验签使用 Windows。

## 五分钟完成第一次安装

在含 `qonic_ext` 和 `qonic_extension_api` 两个目录的 SDK 根目录打开 PowerShell。使用自己的命名空间和署名，保持包 ID 稳定。以下操作均在本地进行。

```powershell
python -B -m qonic_ext init MyCounter --id studio.example.counter --author "Example Studio" --name "我的计数器"
python -B -m qonic_ext validate MyCounter
python -B -m qonic_ext build MyCounter --output MyCounter-1.0.0.qonicext
python -B -m qonic_ext inspect MyCounter-1.0.0.qonicext
```

输出文件在源目录外。已有同名文件和目录不会被覆盖。也可以直接对[完整示例](../../examples/third_party/pulse_counter/manifest.json)所在目录执行 validate 和 build。安装时只分发生成的单个文件。建议同时公布版本、变更、所需权限、依赖、支持的宿主、数据升级策略和文件 SHA-256。不要把源代码工作区当成安装包发送。

进入播放器「设置 → 扩展管理」，选择「从文件安装」或拖入单个本机文件。核对名称、版本、作者声明、来源、依赖和权限。第三方包必须打开「我了解风险并信任此扩展」，再点「确认安装」。取消不写入安装或授权记录。安装后选「立即启用」或「稍后启用」。启用示例后从主菜单选「轻触计数」，第一次应显示本档案已点击 1 次。

## 添加音乐源

[Example Music](../../examples/third_party/example_music/README.md) 复用相同的打包与安装步骤。SDK 1.2.0 起可以登记[音乐源](api/music.md)，用户启用后才进入音乐库。停用会撤销对应播放资格，保留队列条目。

## 修改示例

- 在 `manifest.json` 修改名称、说明和权限。在 `src/pulse_counter/plugin.py` 改菜单文字和处理逻辑。入口为 `pulse_counter.plugin`，须提供顶层无参 `def create()`，使用 UTF-8，入口文件不超过 512 KiB。通过相对导入访问自己的子模块。不得依赖用户安装 pip 包或播放器的私有对象。
- 在 [Manifest 规范](EXTENSION_MANIFEST.md)核对全部字段。第三方必须有 `author`。不要使用 `qonic.*` 或官方作者标识。显示名和作者都是声明，不能决定信任状态。程序与图标须列入 files。将说明、许可证、本地化等放入 `resources/README.txt`、`resources/LICENSE.txt`、`resources/i18n/zh.json` 等受校验资源。示例授权由发布者自行确定。
- `validate` 检查当前目录的声明、依赖、入口、Python 语法和已有文件摘要。编辑后提示 files 过期是预期行为。`build` 从 src 和 resources 重新计算文件表、产生包内新清单并自检，不改源清单。源文件无变化时保留原清单字节。`inspect` 仅验证指定包，不执行入口。命令退出码 0 表示通过，非零时查看文件名与原因。工具无法判断其他播放器实际安装的依赖或官方身份。
- 先调用 [Access 查询](PERMISSIONS.md)，再用[菜单](api/menu.md)、[服务](api/services.md)或[依赖](api/dependencies.md)。按[生命周期](LIFECYCLE.md)释放登记和异步工作，按[独立存档](api/storage.md)约定处理升级。不要在模块导入时写入存档。找不到业务服务时保留独立功能或明确报告依赖不可用。

## 文件格式 v1

标准单卷 ZIP，后缀 `.qonicext`。根目录无包装文件夹。默认使用 STORE，也接受完整 DEFLATE 流。仅普通文件，名字必须是正斜线分隔的 ASCII 路径。禁止自解压前缀、加密、ZIP64、流式数据描述符、目录条目、附加字段、注释、重复名、大小写别名、链接、重解析点、盘符、设备名、ADS 与路径回退。包内文件说明如下。

| 成员 | 契约 |
|---|---|
| manifest.json | 原始 UTF-8 字节，最多 256 KiB。Manifest v1、API v1、当前 SDK 1.2.0，宿主最低版本同时受 minHostVersion 和包格式支持约束。此版播放器为 1.0.0 |
| integrity.json | UTF-8 对象，最多 256 KiB。仅含整数 formatVersion=1、manifestSha256、files、publisher。清单摘要按原始字节计算，files 与清单内文件表逐项相等，全部摘要为小写十六进制 SHA-256。未签名时 publisher 为空字符串 |
| signature.json | 可选，最多 2048 字节。仅含 algorithm、publicKey 与 signature。非空 publisher 必须有有效签名，反之亦然。任何无效签名都导致拒绝 |
| src 与 resources | 恰好等于 files，不含上述元数据。最多 512 项，单项 16 MiB，图标 64 KiB，载荷合计 64 MiB。包含元数据和 ZIP 结构后最多 66 MiB。大于 64 KiB 的单项解压比不得超过 200 倍 |

用[受支持的入口和资源类型](EXTENSION_MANIFEST.md)。图标优先使用小型、含明确宽高的简单几何 SVG，或不含动画及大附加信息的 PNG（至多 512 × 512）。不适合在启用前交给图像解码器的内容显示宿主默认图标。v1 必须有程序入口。即使界面主要由资源组成，Python、QML 或其脚本仍作为可执行代码提示。尚无低风险的纯资源安装类别。

## 可选发布者签名

在 Windows 上选择当前用户控制的仓库外目录，首次使用仅生成一次密钥。以下示例将第二个独立文件签名，用于演练首次安装。已经安装未签名 1.0.0 时，想切换到签名版须先升高版本号。

```powershell
$key = Join-Path $env:LOCALAPPDATA 'counter-author.qonickey'
python -B -m qonic_ext keygen $key
python -B -m qonic_ext build MyCounter --key $key --output Counter-signed.qonicext
python -B -m qonic_ext inspect Counter-signed.qonicext
```

密钥由 [Windows DPAPI](https://learn.microsoft.com/en-us/windows/win32/api/dpapi/nf-dpapi-cryptprotectdata) 按当前用户保护。切勿上传、提交、放入程序目录、示例、日志或安装包。拷贝受保护文件不保证能在另一台设备解锁。当前工具不提供密钥迁移、托管、挂失或轮换。丢失密钥时不要尝试覆盖旧 ID。

采用 [Windows CNG](https://learn.microsoft.com/en-us/windows/win32/api/bcrypt/nf-bcrypt-bcryptsignhash) 的 ECDSA P-256。algorithm 为 `ECDSA-P256-SHA256`。publicKey 为 65 字节非压缩点（04、32 字节 X、32 字节 Y，坐标大端）的标准 Base64。publisher 为这 65 字节的 SHA-256。对 integrity.json **原始字节**取 SHA-256 后签名。signature 为 64 字节的 r 与 s 各 32 字节大端拼接后标准 Base64。[验签](https://learn.microsoft.com/en-us/windows/win32/api/bcrypt/nf-bcrypt-bcryptverifysignature)只证明该密钥与内容的关系，首次应另行核对指纹。未签名包可以被别人改写并重算摘要，第一次收到的包也可能被重新打包成未签名版。对于应有签名的包，遇到缺失或不一致请取消。

## 版本连续性与故障处理

- 每次发布保持 ID，递增三段版本。已签名包必须沿用公钥。更换密钥或降为未签名会被拒绝，卸载后仍保留本机发布者绑定。未签名更新和第一次补签不能证明原作者身份，需再次确认。新增权限在确认页单列。
- 同版本不同内容及降级会被拒绝，避免旧程序误写新存档。已加载旧代码时，完成更新后退出并重新启动，再手动启用新版本。缺少必要依赖、破坏现有依赖或不兼容时保留原程序。
- 受保护历史音乐源另需播放器登记的来源归属及原件或发布者凭证。签名连续的兼容新版本可独立交付。普通作者无需申请此身份。`inspect` 可以核对声明和签名，最终授权由播放器核验。
- ZIP 或摘要异常请从可信来源重新取得原文件。没有入口时检查 src 下的包、`__init__.py` 和 `create`。缺少依赖时先核对提供者和版本。签名失败不能通过再次确认绕过。升级中断后先重启恢复，不要手动改程序目录或登记文件。
- 停用后撤销该实例的贡献。卸载默认保留个人数据。第三方包停用后或在已卸载的存档项可选择「清除扩展数据」，确认后删除当前档案的数据、设置、缓存和备份。先自行备份重要内容。官方包使用各自的数据管理操作。
- 无法正常启动时完整退出，使用 `Launch_Qonic_Recovery.bat` 跳过第三方代码及受保护的可选音乐源，到扩展管理停用或卸载可疑扩展，再使用正常入口。程序异常只能尽力恢复，宿主无法限制同进程代码读取本机文件、联网、阻塞或引发原生崩溃。
