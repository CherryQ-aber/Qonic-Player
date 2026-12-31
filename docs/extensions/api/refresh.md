# 刷新

请求刷新时只传递可重新读取的状态，接收端合并请求并重新投影。在界面线程操作控件。

[接口签名](../SDK_REFERENCE.md) · [能力目录](../capabilities.json) · [扩展开发](../README.md)

## `control.refresh`

available · 控制线程登记和投影，工作线程可请求，纯查询除外 · 本次登记

操作　on_refresh、request_refresh

所需权限　control.refresh

失败处理　失效或无权限拒绝，重复待办合并
