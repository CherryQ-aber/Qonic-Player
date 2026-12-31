import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
    id: root
    required property var theme
    required property var library
    Layout.fillWidth: true
    Layout.topMargin: 14
    enabled: !!library && !library.isScanning
    AddSource { id: picker; theme: root.theme; library: root.library }
    ConfirmRemoval {
        id: confirm
        theme: root.theme
        onConfirmed: (kind,key) => {
            if (kind === "folder") root.library.removeFolder(key)
            else root.library.setSourceRecursive(key, false)
        }
    }
    RowLayout {
        Label {
            Layout.fillWidth: true
            color: root.theme.primaryText
            text: "音乐来源  ·  " + list.count
            font.weight: Font.DemiBold
        }
        Label {
            Layout.fillWidth: true
            visible: !!root.library && root.library.isScanning
            text: root.library ? root.library.scanStatus : ""
            textFormat: Text.PlainText
            elide: Text.ElideMiddle
            color: root.theme.secondaryText
        }
        AppButton {
            theme: root.theme
            text: "添加文件夹"
            glyph: "plus"
            implicitWidth: 126
            onClicked: picker.choose()
        }
    }
    ListView {
        id: list
        objectName: "musicSourceList"
        Layout.fillWidth: true
        Layout.preferredHeight: Math.min(4, count) * 70
        clip: true
        model: root.visible && root.library ? root.library.folderSources || [] : []
        ScrollBar.vertical: QonicScrollBar {
            theme: root.theme
            policy: list.count > 4 ? ScrollBar.AlwaysOn : ScrollBar.AsNeeded
        }
        delegate: RowLayout {
            required property var modelData
            id: row
            width: list.width - 15
            height: 70
            spacing: 10
            ColumnLayout {
                Layout.fillWidth: true
                Layout.minimumWidth: 90
                RowLayout {
                    Label {
                        text: row.modelData.name
                        textFormat: Text.PlainText
                        color: root.theme.primaryText
                        Layout.fillWidth: true
                        elide: Text.ElideRight
                    }
                    Label {
                        text: row.modelData.available ? "可用" : "离线"
                        color: row.modelData.available ? root.theme.accent : root.theme.error
                        font.pixelSize: 12
                    }
                }
                Label {
                    text: row.modelData.path
                    textFormat: Text.PlainText
                    color: root.theme.secondaryText
                    Layout.fillWidth: true
                    elide: Text.ElideMiddle
                    HoverHandler { id: over }
                    QonicTip { message: parent.text; theme: root.theme; requested: over.hovered && parent.truncated }
                }
            }
            PreferenceSwitch {
                theme: root.theme
                objectName: "sourceScope"
                text: "包含子文件夹"
                Layout.fillWidth: false
                Layout.preferredWidth: 140
                checked: row.modelData.recursive
                onClicked: {
                    checked = Qt.binding(() => row.modelData.recursive)
                    const path = row.modelData.path
                    if (row.modelData.recursive)
                        confirm.ask("scope",path,root.library.sourceImpact(path,false))
                    else root.library.setSourceRecursive(path,true)
                }
            }
            AppButton {
                theme: root.theme
                text: "重新扫描"
                implicitWidth: 80
                onClicked: root.library.scanSource(row.modelData.path)
            }
            AppButton {
                theme: root.theme
                quiet: true
                text: "移除来源"
                glyph: "trash"
                iconOnly: true
                implicitWidth: 38
                onClicked: confirm.ask("folder",row.modelData.path,root.library.sourceImpact(row.modelData.path,true))
            }
        }
    }
}
