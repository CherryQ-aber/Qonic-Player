# Qonic Extension SDK

播放器 1.0.0 提供宿主 API v1、SDK 1.2.0 和 `.qonicext` v1。开发一个菜单扩展只需 Python 3.11+ 和本项目的 `qonic_ext`、`qonic_extension_api` 两个目录。独立安装包通过本地文件分发。

1. 跟随[快速入门与包格式](QONICEXT.md)创建、校验和打包，或试用[计数器](../../examples/third_party/pulse_counter/README.md)和[离线音乐源](../../examples/third_party/example_music/README.md)。
2. 在[清单](EXTENSION_MANIFEST.md)写明自己的命名空间、最低版本、依赖和权限。保留 `qonic.*` 给官方扩展。对照[权限](PERMISSIONS.md)及[机器可读能力目录](capabilities.json)，包括传递依赖。只声明需要的权限。保留项不可申请。
3. 从 `qonic_extension_api` 导入[公开类型](SDK_REFERENCE.md)。遵守[生命周期](LIFECYCLE.md)，激活失败也要释放资源。异常按[错误码](ERROR_REFERENCE.md)处理。
4. 需要跨包调用时，先声明[服务](api/services.md)和[依赖](api/dependencies.md)。处理超时与停用，持久操作使用[可靠交付](api/delivery.md)和[收据](api/receipts.md)，[事件](api/events.md)只作通知。可选的[收藏服务](api/collections.md)由独立提供方实现。
5. [接入音乐源](api/music.md)时用 `runtime_available` 查询所需组件。元数据、播放与账号许可分别判断。宿主管理播放链路与撤销。

同一 API 主版本内按最低 SDK 版本和运行时能力判断兼容性。新增可选能力要允许不可用。改动持久格式前备份，旧档案只在迁移成功后升级版本。更新时保留包 ID，有签名的包应沿用受保护的发布者身份。

安装不会启用。Python、JavaScript 和 QML 可能以播放器用户身份在同一个进程运行。权限控制只限制宿主接口，操作系统不会据此隔离代码。签名说明来源连续性，不能保证行为安全。

SDK 与示例中本项目原创部分采用 [GPL-3.0-or-later](../../LICENSE)。技术上支持独立分发，不意味着对进程内组合程序自动授予许可例外。分发前核对实际组合方式、依赖及相应源码义务。示例仅供本地试用，不随播放器自动加载。
