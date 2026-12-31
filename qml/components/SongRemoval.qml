import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Popup {
    id: dialog
    required property var library
    required property var theme
    property var plan: ({})
    property bool block: false
    readonly property var entries: plan.entries || []
    readonly property int diskCount: block ? 0 : entries.filter(item => !item.unavailable).length
    parent: Overlay.overlay
    anchors.centerIn: parent
    width: Math.min(580, parent.width - 40)
    padding: 20
    focus: true
    modal: true
    closePolicy: Popup.CloseOnEscape
    Overlay.modal: Rectangle { color: "#96060a11" }
    background: PopupSurface { paletteTheme: dialog.theme; radius: 16 }

    function ask(action, keys) {
        block = action === "block"
        plan = library.prepareSongRemoval(action, keys)
        if (plan.token) open()
    }
    onOpened: cancel.forceActiveFocus()
    onClosed: {
        if (plan.token) library.finishSongRemoval(plan.token, false)
        plan = ({})
    }
    contentItem: ColumnLayout {
        spacing: 14
        Label {
            font.pixelSize: 19
            font.weight: Font.DemiBold
            color: dialog.theme.primaryText
            text: (dialog.block ? "移除并加入黑名单" : "删除歌曲") + "  ·  " + dialog.entries.length + " 首"
        }
        Label {
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            color: dialog.diskCount ? dialog.theme.error : dialog.theme.primaryText
            text: dialog.block
                ? "保留本地文件。此后扫描会跳过这些路径，可在设置的音乐库中解除黑名单。"
                : (dialog.diskCount ? dialog.diskCount + " 个本地文件将移到系统回收站。回收失败时保留歌曲记录。" : "")
                  + (dialog.diskCount < dialog.entries.length ? "丢失或离线的歌曲只删除记录，不删除磁盘文件。" : "")
        }
        ListView {
            id: files
            objectName: "removalFiles"
            Layout.fillWidth: true
            Layout.preferredHeight: Math.min(240, Math.max(62, contentHeight))
            model: dialog.entries
            clip: true
            spacing: 10
            ScrollBar.vertical: QonicScrollBar { theme: dialog.theme }
            delegate: Column {
                required property var modelData
                width: files.width - 16
                spacing: 3
                Label {
                    width: parent.width
                    textFormat: Text.PlainText
                    elide: Text.ElideRight
                    color: dialog.theme.primaryText
                    text: (dialog.block ? "保留文件" : parent.modelData.unavailable ? "仅删除记录" : "移到回收站")
                          + "  ·  " + parent.modelData.title
                }
                Label {
                    width: parent.width
                    textFormat: Text.PlainText
                    wrapMode: Text.WrapAnywhere
                    text: parent.modelData.path
                    color: dialog.theme.secondaryText
                }
            }
        }
        Label {
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            color: dialog.theme.secondaryText
            text: "同时清除所选记录的歌单关联、收藏、历史和单曲设置，可能解除音源归并。恢复文件不会恢复这些关联。外部歌词和封面文件不受影响。"
        }
        RowLayout {
            Item { Layout.fillWidth: true }
            AppButton {
                id: cancel
                objectName: "cancelSongRemoval"
                theme: dialog.theme
                text: "取消"
                onClicked: dialog.close()
            }
            AppButton {
                objectName: "confirmSongRemoval"
                theme: dialog.theme
                destructive: !dialog.block
                textColor: dialog.block && enabled ? "#ffad54" : foreground
                enabled: !!dialog.library && !dialog.library.isScanning
                implicitWidth: 134
                text: dialog.block ? "移除并加入黑名单" : dialog.diskCount ? "确认删除" : "删除记录"
                onClicked: {
                    dialog.library.finishSongRemoval(dialog.plan.token, true)
                    dialog.close()
                }
            }
        }
    }
}
