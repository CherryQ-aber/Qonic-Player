# 视觉场景

在控制线程申请场景，使用宿主授权的资源和节奏快照。切换、停用和窗口关闭时释放场景。不要在渲染回调中读磁盘。

[接口签名](../SDK_REFERENCE.md) · [能力目录](../capabilities.json) · [扩展开发](../README.md)

## `surface`

adapter · 宿主操作线程 · 本次激活

操作　request_surface、leave_scene

所需权限　surface

失败处理　默认拒绝租约

## `scene`

adapter · 宿主操作线程 · 本次激活

操作　request_scene、leave_scene

所需权限　scene

失败处理　默认拒绝同步租约

## `scene.ui`

available · 宿主操作线程，QML 桥只在界面线程 · 票据有效期

操作　scene、open_scene、invalidate_scene、sceneBridge.state、sceneBridge.active、sceneBridge.playing、sceneBridge.reducedMotion、sceneBridge.demo、sceneBridge.integrated、sceneBridge.pending、sceneBridge.asset、sceneBridge.send、sceneBridge.presented、sceneBridge.cancelPresentation、sceneBridge.close

所需权限　menu、scene、scene.ui

失败处理　拒绝或撤回场景

## `theme`

adapter · 宿主操作线程 · 本次激活

操作　theme

所需权限　theme

失败处理　仅登记描述

## `rhythm`

adapter · 宿主操作线程 · 本次激活

操作　rhythm

所需权限　rhythm

失败处理　无采样返回 None
