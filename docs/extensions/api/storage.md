# 独立存档

按扩展身份与当前用户档案隔离。先读版本，验证旧结构，在独立事务中迁移，成功后更新版本。保留对旧存档的备份。停用时关闭文件和定时器。凭据不能写入普通存档。

[接口签名](../SDK_REFERENCE.md) · [能力目录](../capabilities.json) · [扩展开发](../README.md)

## `resources`

available · 宿主操作线程 · 本次激活

操作　resource

所需权限　无额外权限

失败处理　拒绝越界或校验失败的资源

## `storage`

available · 宿主操作线程 · 当前档案，内容可持久化

操作　storage、has_settings

所需权限　storage

失败处理　拒绝本次调用
