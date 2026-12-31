import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Popup {
    id: about
    objectName: "qonicAboutPopup"
    required property var theme
    required property string version
    parent: Overlay.overlay
    anchors.centerIn: parent
    popupType: Popup.Item
    modal: true
    focus: true
    padding: theme.spaceXl
    readonly property var updates: typeof qonicUpdates !== "undefined" ? qonicUpdates : null
    width: Math.min(520, parent ? parent.width - 32 : 520)
    height: Math.min(parent ? parent.height - 32 : 560, header.implicitHeight + details.contentHeight
                     + topPadding + bottomPadding + 2 * theme.spaceMd + 1)
    closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
    onOpened: {
        details.contentItem.contentY = 0
        closeButton.forceActiveFocus(Qt.OtherFocusReason)
    }

    background: PopupSurface {
        paletteTheme: about.theme
        radius: 20
        Rectangle {
            anchors.fill: parent
            anchors.margins: 1
            color: about.theme.background
            opacity: .48 * about.theme.glassMix * (1 - about.theme.interfaceStyle.amount)
            radius: parent.radius - 1
        }
    }
    contentItem: ColumnLayout {
        Accessible.name: "关于 Qonic"
        Accessible.role: Accessible.Dialog
        spacing: about.theme.spaceMd
        RowLayout {
            id: header
            Layout.fillWidth: true
            spacing: about.theme.spaceMd
            Glyph {
                implicitWidth: 42
                implicitHeight: 42
                kind: "brand"
                ink: about.theme.mint
            }
            Column {
                Layout.fillWidth: true
                spacing: 3
                Label {
                    text: about.updates ? about.updates.view.product : "Qonic Player"
                    color: about.theme.primaryText
                    font.pixelSize: 21
                    font.weight: Font.Bold
                }
                Row {
                    spacing: 10
                    Label {
                        objectName: "qonicVersion"
                        text: "版本 " + about.version
                        color: about.theme.secondaryText
                        font.pixelSize: about.theme.typeControl
                    }
                    Label {
                        text: about.updates ? about.updates.view.channel + "   ·   " + about.updates.view.platform : ""
                        color: about.theme.mutedText
                        font.pixelSize: about.theme.typeControl
                    }
                }
            }
            AppButton {
                id: closeButton
                objectName: "qonicAboutClose"
                Layout.preferredWidth: 64
                theme: about.theme
                text: "关闭"
                quiet: true
                onClicked: about.close()
                Keys.onReturnPressed: about.close()
                Keys.onEnterPressed: about.close()
            }
        }
        Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: about.theme.hairline }
        QonicScrollView {
            id: details
            objectName: "qonicUpdateScroll"
            theme: about.theme
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.minimumHeight: 0
            clip: true
            contentWidth: availableWidth
            contentHeight: updateLoader.implicitHeight
            Loader {
                id: updateLoader
                width: details.availableWidth - 12
                active: about.visible && !!about.updates
                sourceComponent: SoftwareUpdate {
                    manager: about.updates
                    theme: about.theme
                    onPostponed: about.close()
                    onShowActions: details.contentItem.contentY = Math.max(0, details.contentHeight - details.availableHeight)
                }
            }
        }
    }
}
