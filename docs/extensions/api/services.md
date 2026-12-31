# 服务调用

在清单提供或声明使用的服务和操作，登记后再发现。调用要有超时，释放时撤销观察和登记。查询不得产生写入。命令结果未知时，按业务键对账再决定是否重试。

[接口签名](../SDK_REFERENCE.md) · [能力目录](../capabilities.json) · [扩展开发](../README.md)

## `services.provide`

available · 宿主操作线程 · 服务登记至撤销

操作　services.provide

所需权限　services.provide

失败处理　拒绝未声明或冲突的服务

## `services.use`

available · 非阻塞提交，按接收方串行 · 双方当前激活及服务登记

操作　services.discover、services.watch、services.query、services.command

所需权限　services.use

失败处理　SDKError 或 Outcome
