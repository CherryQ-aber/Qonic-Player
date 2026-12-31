# 活动

按用户同意范围观察。暂停、定位、跳转和来源资格变化时重建上下文。连续播放时间不能由单个播放事件推断。

[接口签名](../SDK_REFERENCE.md) · [能力目录](../capabilities.json) · [扩展开发](../README.md)

## `activity.v1`

available · 控制操作、活动投递、历史预览分离 · 本档案当前授权

操作　activity_scope、activity_suspended、inhibit_activity、observe_activity、drain_activity、holdings、holdings_revision、confirm_holdings、wake_activity

所需权限　activity.v1、events、storage

失败处理　停止接收并报告未确认记录

## `media.v1`

available · 宿主操作线程 · 本次授权或有效舞台

操作　capture_metadata、present_media、hide_media、sceneBridge.mediaInfo

所需权限　activity.v1、events、media.v1、menu、scene、scene.ui、storage

失败处理　撤销卡片或拒绝请求
