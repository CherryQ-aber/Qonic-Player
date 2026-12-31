import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Popup {
    id: dialog
    required property var theme
    required property string heading
    required property string detail
    required property string actionText
    signal confirmed()

    parent: Overlay.overlay
    anchors.centerIn: parent
    modal: true
    focus: true
    closePolicy: Popup.CloseOnEscape
    width: 402
    padding: 22
    background: PopupSurface { paletteTheme: dialog.theme }
    onOpened: cancelButton.forceActiveFocus()
    contentItem: ColumnLayout {
        spacing: 14
        Label {
            font.pixelSize: 17
            font.weight: Font.DemiBold
            color: dialog.theme.primaryText
            text: dialog.heading
        }
        Label {
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            font.pixelSize: dialog.theme.typeControl
            color: dialog.theme.secondaryText
            text: dialog.detail
        }
        RowLayout {
            Layout.alignment: Qt.AlignRight
            AppButton {
                id: cancelButton
                objectName: "accountCancelChange"
                theme: dialog.theme
                text: "取消"
                onClicked: dialog.close()
            }
            AppButton {
                objectName: "accountConfirmChange"
                theme: dialog.theme
                destructive: true
                implicitWidth: 110
                text: dialog.actionText
                onClicked: {
                    dialog.close()
                    dialog.confirmed()
                }
            }
        }
    }
}
