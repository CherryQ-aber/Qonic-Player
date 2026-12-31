import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Popup {
    id: dialog
    required property var theme
    objectName: "removalConfirmation"
    parent: Overlay.overlay
    anchors.centerIn: Overlay.overlay
    width: 394
    padding: 20
    modal: true
    enter: Transition {
        NumberAnimation { property: "opacity"; from: 0; to: 1; duration: dialog.theme.feedbackMs }
    }
    Overlay.modal: Rectangle { color: "#96060a11" }
    focus: true
    closePolicy: Popup.CloseOnEscape
    property string kind
    property var key
    signal confirmed(string kind, var key)
    function ask(action, identity, message) {
        kind = action
        key = identity
        description.text = message
        open()
    }
    onOpened: cancel.forceActiveFocus()
    background: PopupSurface {
        radius: dialog.theme.largeSurfaceRadius
        paletteTheme: dialog.theme
    }
    contentItem: ColumnLayout {
        spacing: 16
        Label {
            id: description
            textFormat: Text.PlainText
            Layout.fillWidth: true
            color: dialog.theme.primaryText
            wrapMode: Text.Wrap
            maximumLineCount: 8
            elide: Text.ElideMiddle
        }
        RowLayout {
            Item { Layout.fillWidth: true }
            AppButton {
                id: cancel
                objectName: "cancelRemoval"
                theme: dialog.theme
                text: "取消"
                onClicked: dialog.close()
            }
            AppButton {
                objectName: "confirmRemoval"
                destructive: ["remove","playlist","folder","scope"].includes(dialog.kind)
                theme: dialog.theme
                text: dialog.kind === "playlist" ? "删除歌单" : dialog.kind === "folder" ? "移除来源" : dialog.kind === "scope" ? "缩小范围" : "确认"
                onClicked: {
                    dialog.close()
                    dialog.confirmed(dialog.kind, dialog.key)
                }
            }
        }
    }
}
