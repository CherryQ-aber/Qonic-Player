# 错误与恢复策略

[开发手册](README.md) · [任务索引](capabilities.json) · [完整签名](SDK_REFERENCE.md) · [错误处置](ERROR_REFERENCE.md) · [机器目录](capabilities.json)

由公开 SDK 1.2.0 生成，宿主 API 1。

按 `ErrorCode` 在 `ERRORS` 读取 `ErrorPolicy`。适用于 SDK 新增同步拒绝 `SDKError.code`、服务状态 `ServiceStatus.error` 和异步 `Outcome.error`。先按主码处理。指令进入处理器以后中断，主码为 RESULT_UNKNOWN，`cause` 说明中断原因，不能拿 cause 列的副作用判断覆盖主码。成功时 error 为 None。

“停止”仅针对当前功能。提示为“静默”时保留诊断，避免弹窗。正式 v1 原异常见[兼容规则](README.md)。只记录业务允许的错误码和请求 ID，不把异常栈、文件、原始参数或媒体信息投影给用户。

| ErrorCode | 条件 | 重试 | 可能产生业务结果 | 推荐处理 | 用户提示 | 停止 |
|---|---|---|---|---|---|---|
| `CAPABILITY_UNAVAILABLE` | 宿主无可用端口或功能未开放 | 环境改变后 | 否 | 隐藏该功能 | 静默 | 是 |
| `PERMISSION_DENIED` | 能力、服务或操作未获准 | 修正声明和授权后 | 否 | 停止调用并检查最小权限 | 此功能尚未获准使用 | 是 |
| `SERVICE_NOT_FOUND` | 没有安装声明该服务的提供方 | 安装后 | 否 | 保留独立功能并观察状态 | 需要先安装对应扩展 | 否 |
| `SERVICE_DISABLED` | 提供方已安装但没有活动登记 | 重新可用后 | 否 | 丢弃引用并等待恢复 | 相关服务未启用 | 否 |
| `VERSION_INCOMPATIBLE` | 主版本不同、版本过低或缺少约定操作 | 更新后 | 否 | 核对最低版本及操作 | 需要兼容版本 | 是 |
| `INVALID_ARGUMENT` | 参数、键、调用方式或重复登记无效 | 修正参数后 | 否 | 核对签名 | 静默 | 否 |
| `INVALID_PAYLOAD` | 字段、类型、取值或大小不符合契约 | 修正数据后 | 否 | 核对输入与查询结果结构 | 静默 | 否 |
| `DEPENDENCY_MISSING` | 必需包、服务或能力缺失 | 依赖恢复后 | 否 | 检查依赖图和用户选择 | 缺少必要扩展或服务 | 是 |
| `DEPENDENCY_CYCLE` | 必需边成环或调用形成回路 | 拆环后 | 否 | 改为可选观察或单向查询 | 扩展依赖存在循环 | 是 |
| `REQUEST_CANCELLED` | 查询取消或指令开始前取消 | 仅新用户意图 | 否 | 丢弃旧请求 | 静默 | 否 |
| `REQUEST_TIMEOUT` | 查询到期或指令开始前到期 | 有界退避 | 否 | 减少并发并核实可用性 | 服务未及时响应 | 否 |
| `QUEUE_FULL` | 待执行任务或回调额度已满 | 有界退避 | 否 | 合并读取并降低发送速度 | 服务繁忙，请稍后再试 | 否 |
| `STALE_GENERATION` | 激活已撤销或服务登记已更替 | 重新发现后 | 否 | 丢弃旧引用 | 静默 | 否 |
| `PROVIDER_FAILED` | 激活失败或查询处理异常 | 恢复后 | 否 | 降级并记录错误码 | 相关扩展暂不可用 | 否 |
| `RESULT_UNKNOWN` | 指令已进入处理器，未获得可信确认 | 不得盲重试 | 是 | 按原幂等键查询业务记录 | 操作结果待确认 | 是 |
| `SERVICE_CONFLICT` | 同一服务 ID 有重复声明或注册 | 解决冲突后 | 否 | 核对所有者和版本命名空间 | 服务登记冲突 | 是 |
| `SOURCE_CONFLICT` | 来源 ID 与扩展不一致、受保护或重复 | 修正注册后 | 否 | 每个扩展只用自身 ID 登记一次 | 音乐源身份不匹配或已登记 | 是 |
| `SOURCE_INVALID` | 目录类型、回调或播放声明无效 | 修正声明后 | 否 | 检查目录和媒体能力 | 音乐源能力或处理器无效 | 是 |

业务状态通过 [DeliveryState 与回执](api/receipts.md) 判断。本地存储失败、交付器诊断及收藏视图状态见[排查路径](ERROR_REFERENCE.md)。

[服务调用与恢复](api/services.md) · [依赖管理](api/dependencies.md) · [排查路径](ERROR_REFERENCE.md)
