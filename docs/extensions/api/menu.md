# 菜单与通知

登记后按宿主令牌更新和释放。通知依赖菜单授权。可运行示例见 [计数器](../../../examples/third_party/pulse_counter/README.md)。

[接口签名](../SDK_REFERENCE.md) · [能力目录](../capabilities.json) · [扩展开发](../README.md)

## `settings`

available · 宿主操作线程 · 管理项登记至释放

操作　settings

所需权限　settings

失败处理　拒绝本次调用

## `menu`

available · 宿主操作线程 · 菜单登记至释放

操作　menu、update_menu

所需权限　menu

失败处理　拒绝本次调用

## `notification`

available · 宿主操作线程 · 菜单有效期

操作　unread、notify

所需权限　menu、notification

失败处理　拒绝本次调用

## `notice.v1`

available · 宿主操作线程 · 当前提示令牌

操作　notice、dismiss_notice

所需权限　menu、notice.v1、notification

失败处理　拒绝本次调用
