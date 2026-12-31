pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
    id: panel
    required property var theme
    required property var manager
    readonly property var info: manager.view
    property bool expanded: false
    property bool confirming: false
    signal showActions()
    spacing: theme.spaceMd

    function size(bytes) {
        if (bytes < 1048576) return (bytes / 1024).toFixed(1) + " KiB"
        return (bytes / 1048576).toFixed(1) + " MiB"
    }

    component Copy: Label {
        Layout.fillWidth: true
        color: panel.theme.secondaryText
        textFormat: Text.PlainText
        wrapMode: Text.Wrap
        lineHeight: 1.25
        font.pixelSize: panel.theme.typeControl
    }
    component Action: AppButton {
        id: action
        theme: panel.theme
        implicitWidth: Math.max(76, metrics.advanceWidth + 26 + (glyph ? 22 : 0))
        TextMetrics {
            id: metrics
            font.pixelSize: panel.theme.typeControl
            text: action.text
        }
    }

    RowLayout {
        Layout.fillWidth: true
        spacing: panel.theme.spaceMd
        ColumnLayout {
            Layout.fillWidth: true
            spacing: 4
            Copy {
                text: "软件更新"
                font.weight: Font.DemiBold
                color: panel.theme.primaryText
                font.pixelSize: 16
            }
            Copy {
                objectName: "updateStatus"
                text: panel.info.status
                color: panel.info.error ? panel.theme.error : panel.info.badge ? panel.theme.accent
                                                                             : panel.theme.secondaryText
            }
        }
        Action {
            objectName: "checkUpdate"
            glyph: "refresh"
            text: panel.info.state === "checking" ? "正在检查" : "检查更新"
            enabled: !panel.info.busy && !panel.confirming
            selected: !panel.info.version
            onClicked: {
                panel.expanded = false
                panel.manager.check()
            }
        }
    }

    Copy {
        font.pixelSize: panel.theme.typeMetadata
        color: panel.theme.mutedText
        text: panel.info.checked === "尚未检查" ? "尚无成功检查记录" : "上次成功检查　" + panel.info.checked
    }

    ColumnLayout {
        visible: !!panel.info.version
        Layout.fillWidth: true
        spacing: panel.theme.spaceSm
        Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: panel.theme.hairline }
        RowLayout {
            Layout.fillWidth: true
            Copy {
                objectName: "updateVersion"
                text: "版本 " + panel.info.version
                color: panel.theme.primaryText
                font.weight: Font.DemiBold
                font.pixelSize: 16
            }
            Copy {
                Layout.fillWidth: false
                text: panel.info.date + "   ·   " + panel.size(panel.info.size)
            }
        }
        Copy {
            objectName: "updateNotes"
            color: panel.theme.primaryText
            text: panel.expanded ? "•  " + panel.info.notes.join("\n•  ") : (panel.info.notes[0] || "")
            maximumLineCount: panel.expanded ? 5000 : 2
            elide: Text.ElideRight
        }
        Action {
            objectName: "updateDetails"
            visible: panel.info.notes.length > 1 || panel.info.notes[0]?.length > 32
            text: panel.expanded ? "收起更新日志" : "完整更新日志"
            glyph: panel.expanded ? "" : "down"
            quiet: true
            onClicked: panel.expanded = !panel.expanded
        }
        ColumnLayout {
            Layout.fillWidth: true
            visible: panel.info.state !== "offer"
            spacing: 6
            Rectangle {
                Layout.fillWidth: true
                implicitHeight: 5
                radius: 3
                color: panel.theme.border
                Rectangle {
                    radius: parent.radius
                    height: parent.height
                    width: parent.width * Math.min(1, Math.max(0, panel.info.progress))
                    color: panel.theme.accent
                }
            }
            Copy {
                objectName: "updateProgress"
                font.pixelSize: panel.theme.typeMetadata
                text: (panel.info.state === "unpacking" ? "解压 " : "")
                    + Math.floor(panel.info.progress * 100) + "%    "
                    + panel.size(panel.info.received) + " / " + panel.size(panel.info.size)
                    + (panel.info.state === "downloading" ? "    " + panel.size(panel.info.speed) + "/s" : "")
            }
        }
        Copy {
            visible: panel.confirming
            text: "将保存设置和本地播放进度，退出播放器及托盘，安装后重新打开。更新会保留上一版到下次下载。"
            color: panel.theme.primaryText
        }
        Flow {
            Layout.fillWidth: true
            Layout.topMargin: 4
            spacing: panel.theme.spaceSm
            Action {
                objectName: "updateDownload"
                visible: ["offer", "paused", "saved", "retry"].includes(panel.info.state)
                text: panel.info.state === "offer" ? "下载更新" : panel.info.state === "retry" ? "重试" : "继续下载"
                glyph: "moveDown"
                selected: true
                onClicked: panel.manager.download()
            }
            Action {
                objectName: "updatePause"
                visible: panel.info.state === "downloading"
                text: "暂停"
                onClicked: panel.manager.pause()
            }
            Action {
                objectName: "updateRestart"
                visible: panel.info.state === "ready" && !panel.confirming
                text: "重启并更新"
                selected: true
                onClicked: {
                    panel.confirming = true
                    Qt.callLater(panel.showActions)
                }
            }
            Action {
                objectName: "updateConfirm"
                visible: panel.confirming
                text: "确认重启"
                selected: true
                onClicked: {
                    panel.confirming = false
                    panel.manager.restart()
                }
            }
            Action {
                objectName: "updateLater"
                visible: ["offer", "ready"].includes(panel.info.state)
                text: panel.info.state === "ready" ? "稍后安装" : "稍后提醒"
                onClicked: {
                    panel.confirming = false
                    panel.manager.later()
                    panel.postponed()
                }
            }
            Action {
                objectName: "updateSkip"
                visible: panel.info.state === "offer"
                text: "跳过此版本"
                quiet: true
                onClicked: panel.manager.skip()
            }
            Action {
                objectName: "updateCancel"
                visible: !!panel.info.version && !panel.confirming
                         && !["offer", "checking", "starting", "cancel", "stopping"].includes(panel.info.state)
                text: ["ready", "conflict"].includes(panel.info.state) ? "移除更新包" : "取消下载"
                quiet: true
                onClicked: panel.manager.cancel()
            }
        }
    }
    signal postponed()
    Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: panel.theme.hairline }
    ColumnLayout {
        Layout.fillWidth: true
        spacing: 1
        PreferenceSwitch {
            objectName: "autoUpdate"
            theme: panel.theme
            text: "自动检查更新"
            checked: panel.info.enabled
            onClicked: panel.manager.setAutomatic(checked)
        }
        Copy {
            font.pixelSize: panel.theme.typeMetadata
            text: panel.info.configured ? "每天最多检查一次。下载和重启都由你决定。"
                                       : "配置正式来源后，每天最多检查一次。不会自动下载或安装。"
        }
    }
}
