# 观察与事件

订阅时保存释放句柄。事件可丢失或合并，恢复后重新查询当前权威状态，避免用消息计数生成永久数据。

[接口签名](../SDK_REFERENCE.md) · [能力目录](../capabilities.json) · [扩展开发](../README.md)

## `events`

available · 宿主操作线程 · 订阅至释放

操作　subscribe

所需权限　events

失败处理　异常撤销观察者及必要下游

## `events.publish`

available · 提供方非阻塞发布 · 服务登记至撤销

操作　services.publish

所需权限　events.publish、services.provide

失败处理　拒绝或部分投递

## `events.subscribe`

available · 按接收方串行 · 订阅至释放

操作　services.subscribe

所需权限　events.subscribe、services.use

失败处理　异常隔离，过期丢弃
