# 轻触计数

独立示例 `aurora.counter`，作者声明为 Aurora Lab。无需源码登记、开发模式或账号。在 SDK 根目录运行以下命令。

```powershell
python -B -m qonic_ext validate examples/third_party/pulse_counter
python -B -m qonic_ext build examples/third_party/pulse_counter -o PulseCounter.qonicext
python -B -m qonic_ext inspect PulseCounter.qonicext
```

在扩展管理选择该文件，查看风险并自行确认，安装后单独启用。每次点击主菜单「轻触计数」仅更新本扩展的 count.txt。停用后菜单消失，卸载保留计数，重装启用后继续。可在管理页单独确认清除。本示例不会自动加入播放器。更多步骤见[开发和分发](../../../docs/extensions/QONICEXT.md)。
