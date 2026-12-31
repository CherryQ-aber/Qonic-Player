# 权限与实际可用性

[完整签名](SDK_REFERENCE.md) · [按任务查询全部传递权限](capabilities.json)

## 调用前依次核对

1. **公开契约**。读取 `CAPABILITIES` 的 Capability。先看 status 和 version，再看 supported_operations、required_permissions 和 dependencies。声明只从 `PERMISSIONS` 选取。静态信息不能证明本次获准。
2. **本次激活**。`ctx.capabilities` 返回 Access。只读的 `ctx.capabilities.declared` 是申请集合，`ctx.capabilities.granted` 是宿主策略裁剪后的集合。两者都是 frozenset。宿主可缩减已审核的权限，缺少前置权限时连带移除依赖项。持有的旧 Access 在撤销后返回空集合和 False。
3. **当前操作**。`ctx.capabilities.allows` 接受能力 ID、可选操作和同主版本最低要求。预检针对当前调用线程。在普通工作线程读取 Access 不会获得控制操作许可，投影请求和获准的独立活动工作接口按各自的线程规则处理。操作名按目录填写，如 `observe_activity` 或 `services.query`。未开放、未授权、缺少端口或不兼容返回 False。错误参数类型或不合法版本可能抛 SDKError。检查不预留队列、资源、可见性或业务资格。
4. **业务同意与输入**。在提交前再次核对用户意愿。服务调用另查发现结果、请求的操作和输入。媒体记录需要单独授权。用户没有同意、收回授权或来源变更时，停止接收和展示相应字段。不能从一个成功返回推断其他操作也获准。

本页所有读取均为本地同步操作。服务工作线程可检查本实例的 Access 与 Services，不能借此调用菜单或页面。静态目录可脱离播放器读取。无需主动释放 Access，不能跨激活复用。方法最低 SDK 1.0.0。失败处理见[版本兼容](README.md)与[错误表](ERROR_REFERENCE.md)。

## 组合权限

| 目标 | 同时具备 |
|---|---|
| 仅作菜单、设置项或宿主事件 | 分别为 menu、settings 或 events。这些权限不会自动提供持久化 |
| 通知、短提示 | notification 加 menu。短提示再加 notice.v1 |
| 正式独立页 | scene.ui、scene、menu |
| 用户行为 | activity.v1、events、storage，且存在授权端口和业务同意 |
| 媒体卡与最小元数据 | media.v1 加上独立页与用户行为的完整权限组。按明确用户手势请求再次播放 |
| 提供、调用 | services.provide 配 providedServices，services.use 配 serviceDependencies |
| [提供音乐源](api/music.md) | music.sources.v1 与 music.catalog.v1。按需增加 music.search.v1 和 music.playback.v1，歌词或封面再加 music.metadata.v1。只读本包登记与自身播放状态 |
| 跨包事件 | 发布另需 events.publish，订阅另需 events.subscribe。宿主 events 权限不能替代它们 |

## 可信代码的边界

可信目录、程序文件、收据和运行代次由宿主管理。禁止经公开消息或页面输出账号凭据、Cookie、Token、私有地址、在线播放地址、未授权行为、原始音频、系统路径、其他档案、实例或内部对象。受限结构降低误传风险，不能阻止蓄意编码。存储目录指向本档案，Python 进程仍拥有系统权限。第三方发布无需官方审核，启用前由用户判断来源。已签名扩展同样没有操作系统级沙箱，不能依靠 SDK 阻止恶意 Python、QML 或 JavaScript。

受保护的历史来源另声明媒体读取、来源界面、网络、账号会话、平台编辑与诊断用途。用户先确认安装，之后再决定启用、是否登录和提交每次操作。这些用途不属于普通权限索引。扩展间关系、用户的 SDK 授权和运行组件检查都不能获得其他来源的会话。与账号同时使用时建议只启用可信代码。参见[音乐源](api/music.md)。

测试时缩减提供者权限后验证其注册失败，客户端保留独立功能。不要在用户侧复制异常原文。


## 重新授权的边界

权限分为清单申请、宿主许可和业务层同意。宿主按档案保存明确的授权集合并与进程策略取交集。调用者不能在 SDK 中自行加权。停用、卸载保留的限制在重装后仍适用。收回权限先退休受影响的服务与回调，再按有效权限和启用意愿重建实例。旧 Access、Service 或 Release 不能转移给新实例。保存设置失败应停止当前操作并提示用户核对，不能假定撤销已跨重启保存。

可选服务按[降级示例](api/dependencies.md)判断。`control.refresh` 只提供投影请求，不能代替菜单和页面授权。获取收藏另需[来源资格](api/collections.md)，读取仍经过可见性过滤。


## 面向用户的十二类能力

[能力索引](capabilities.json)仍为机器 ID、配套权限与线程限制的来源。内建 lifecycle、resources、capabilities、dependencies、runtime.v1 无需申请。界面会显示声明项及 ID。当前文件安装使用整包确认，已有的策略上限继续有效，不提供逐项扩权开关。

| 用途 | 当前 SDK 边界 |
|---|---|
| 当前播放状态读取 | events 仅限已定义宿主事件。scene.ui 页面桥提供 playing 等有限状态。没有通用实时播放会话访问权 |
| 节奏和场景数据 | rhythm 为适配能力，只取已有节奏帧，未接线时可能无值。无原始音频、分析器或第二套播放链路 |
| 视觉场景 | scene、surface、theme 是受控描述或租约。scene.ui 还需 scene 和 menu，允许执行 QML，不能按静态资源降级提示 |
| 独立存储 | storage 只授予本包本档案的 SDK 路径。不得查找其他扩展或其他档案 |
| 菜单与交互 | menu、settings、notification、notice.v1、control.refresh 分别按登记范围及当前代次检查 |
| 扩展间服务 | services.use、services.provide、events.subscribe、events.publish 另需具体服务与操作声明。服务所有者须验证业务资格 |
| 播放控制 | media.v1 仅有特定媒体卡片与宿主复核的播放请求。通用播放、跳曲和队列写入未开放 |
| 音乐库访问 | activity.v1 需要 storage、events。仅限已同意的活动和受限持有量快照。media.v1 另需 activity.v1 和 scene.ui。音乐源只能向宿主提供自己的目录并接收用户向它提交的搜索。无全库任意读写接口 |
| 网络 | 无通用网络代理或可声明权限。未来须明确域名、请求类别和撤销 |
| 账号 | 无登录、Cookie、凭据、令牌或账号写入接口。未来凭据应由宿主持有，扩展仅拿短期授权句柄 |
| 外部数据写入 | 无通用外写或远程账号写权限。未来必须按目标、用途、同意和失败恢复单列契约 |
| 本地文件 | 只能通过宿主接口取自身已核验资源和私有目录。任意文件读取、修改音频和批量写入不属于 SDK 能力 |

未开放表示宿主不提供接口。进程内代码仍可能直接使用系统或 Python API，拥有当前登录用户可用的权限。签名不能替代审查。不要运行来源可疑的包。
