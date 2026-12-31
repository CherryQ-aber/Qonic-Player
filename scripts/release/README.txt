Qonic Player 1.0.0 · Windows x64
Cherry Q

正式下载与源码 https://github.com/CherryQ-aber/Qonic-Player/releases/tag/v1.0.0
本版未进行 Windows 代码签名。请核对下载页 SHA-256。更新清单另行签名。

首次使用
安装版可从开始菜单打开，也可以运行安装目录下 Player\QonicPlayer.exe。
免安装版请先完整解压，在 Qonic Player 文件夹中双击 QonicPlayer.exe。
请勿单独移动 EXE，也不要把音乐或导出视频保存在程序目录内。
完成首次使用引导，添加本地音乐，选择输出设备。录制使用本地音频和可写的输出目录。
主程序自带运行组件，无需另装 Python、Qt 或 FFmpeg。

个人数据
两种版本共用 %LOCALAPPDATA%\CherryQ Studio\Qonic Player Desktop
卸载默认保留个人数据。卸载前需要清除登录凭据时，请先在相应扩展中退出账号。
备份前请从托盘完全退出，再复制整个数据目录。另行备份原始音乐和导出视频。
不要将程序安装或解压到个人数据目录，也不要把程序目录或个人数据目录公开上传。

扩展
在扩展管理中选择从文件安装，或拖入 .qonicext。安装版可选注册扩展文件打开方式。
先核对来源、说明、权限和风险，确认后安装，再决定是否启用。
未签名扩展无法验证发布者。进程内代码能以当前用户权限访问文件和网络。
若扩展引起启动问题，完全退出后在程序目录运行 QonicRecovery.exe，
停用有问题的扩展再正常启动。恢复启动会跳过第三方和可选音乐源。

更新与修复
首次正式版需要单独下载。关于 Qonic 或设置中可以管理软件更新。
更新使用完整 ZIP，经确认后退出并更换程序。请保留程序旁的更新工作目录。
更新中断且原目录暂不可用时，在同级的「原目录名.qonic-update」中运行
helper\QonicUpdater.exe 恢复。请勿单独运行主程序目录下的 QonicUpdater.exe。
安装版请重运行相同或更高版本的安装器。免安装版可完整解压到新目录后切换。
第三方声明见 THIRD_PARTY_NOTICES.txt 和 licenses 目录。
