import QtQuick
import QtQuick.Layouts
import QtQuick.Controls
import QtQuick.Dialogs

Popup {
    id: panel
    required property var library
    required property var theme
    function choose() { folder.open() }
    FolderDialog {
        id: folder
        title: "添加音乐来源"
        onAccepted: { nested.checked = false; panel.open() }
    }
    parent: Overlay.overlay
    anchors.centerIn: parent
    modal: true
    focus: true
    width: 440
    padding: 20
    background: PopupSurface { paletteTheme: panel.theme; radius: 16 }
    contentItem: ColumnLayout {
        spacing: 12
        Label { text: "添加音乐来源"; color: panel.theme.primaryText; font.pixelSize: 19 }
        Label {
            Layout.fillWidth: true
            color: panel.theme.secondaryText
            wrapMode: Text.WrapAnywhere
            maximumLineCount: 5
            elide: Text.ElideMiddle
            textFormat: Text.PlainText
            text: panel.visible ? panel.library.folderLabel(folder.selectedFolder) : ""
        }
        PreferenceSwitch { id: nested; text: "包含子文件夹"; theme: panel.theme }
        RowLayout {
            Item { Layout.fillWidth: true }
            AppButton { text: "取消"; theme: panel.theme; quiet: true; onClicked: panel.close() }
            AppButton {
                theme: panel.theme
                text: "添加并扫描"
                implicitWidth: 110
                selected: true
                onClicked: { panel.library.addFolder(folder.selectedFolder, nested.checked); panel.close() }
            }
        }
    }
}
