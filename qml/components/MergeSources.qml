import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Popup {
    id: dialog
    required property var library
    required property var theme
    property var pair: null
    property string preferred: ""
    property string errorText: ""
    parent: Overlay.overlay
    anchors.centerIn: parent
    width: Math.min(592, parent.width - 40)
    padding: 22
    focus: true
    modal: true
    closePolicy: Popup.CloseOnEscape
    Overlay.modal: Rectangle { color: "#96060a11" }
    background: PopupSurface {
        radius: dialog.theme.largeSurfaceRadius
        paletteTheme: dialog.theme
    }

    function ask(record) {
        pair = record
        const ready = pair.sources.filter(file => file.ready)
        preferred = ready.length === 1 ? ready[0].key : ""
        errorText = ""
        open()
    }
    onOpened: cancel.forceActiveFocus()
    onClosed: pair = null

    contentItem: ColumnLayout {
        spacing: 14
        Label {
            text: "归并音源"
            font.pixelSize: 19
            font.weight: Font.DemiBold
            color: dialog.theme.primaryText
        }
        Label {
            Layout.fillWidth: true
            text: "确认两者是同一版本后，选择默认音源。下次加载时生效。"
            wrapMode: Text.Wrap
            color: dialog.theme.primaryText
        }
        QonicScrollView {
            theme: dialog.theme
            id: files
            Layout.fillWidth: true
            Layout.preferredHeight: Math.min(options.implicitHeight, dialog.parent.height * 0.48)
            contentWidth: availableWidth
            ScrollBar.horizontal.policy: ScrollBar.AlwaysOff
            clip: true
            ColumnLayout {
                id: options
                width: files.availableWidth - (implicitHeight > files.height ? 12 : 0)
                spacing: 8
                Repeater {
                    model: dialog.pair ? dialog.pair.sources : []
                    RadioButton {
                        id: choice
                        required property int index
                        required property var modelData
                        readonly property string letter: index === 0 ? "A" : "B"
                        objectName: "preferSource" + letter
                        Layout.fillWidth: true
                        enabled: modelData.ready
                        checked: dialog.preferred === modelData.key
                        hoverEnabled: true
                        padding: 12
                        leftPadding: 42
                        Accessible.name: "默认音源 " + letter + " " + modelData.path + " " + modelData.state
                        onClicked: {
                            dialog.preferred = modelData.key
                            dialog.errorText = ""
                        }
                        indicator: Rectangle {
                            x: 13
                            anchors.verticalCenter: parent.verticalCenter
                            width: 17
                            height: 17
                            radius: 9
                            color: "transparent"
                            border.color: choice.checked ? dialog.theme.accent : dialog.theme.secondaryText
                            Rectangle {
                                anchors.centerIn: parent
                                width: 9
                                height: 9
                                radius: 5
                                color: dialog.theme.accent
                                visible: choice.checked
                            }
                        }
                        background: Rectangle {
                            color: choice.checked ? dialog.theme.selected
                                 : choice.hovered ? dialog.theme.hover : dialog.theme.input
                            radius: dialog.theme.buttonRadius
                            border.width: choice.visualFocus ? 2 : 1
                            border.color: choice.checked || choice.visualFocus ? dialog.theme.accent : "transparent"
                        }
                        contentItem: ColumnLayout {
                            spacing: 5
                            RowLayout {
                                Label {
                                    text: choice.letter
                                    color: dialog.theme.accent
                                    font.bold: true
                                }
                                Label {
                                    Layout.fillWidth: true
                                    text: choice.modelData.name
                                    textFormat: Text.PlainText
                                    elide: Text.ElideMiddle
                                    color: dialog.theme.primaryText
                                }
                                Label {
                                    text: choice.enabled ? choice.modelData.format + " · " + choice.modelData.duration
                                                         : choice.modelData.state
                                    color: choice.enabled ? dialog.theme.secondaryText : dialog.theme.error
                                }
                            }
                            Label {
                                Layout.fillWidth: true
                                text: choice.modelData.path
                                textFormat: Text.PlainText
                                wrapMode: Text.WrapAnywhere
                                font.pixelSize: 12
                                color: dialog.theme.secondaryText
                            }
                        }
                    }
                }
            }
        }
        Label {
            Layout.fillWidth: true
            wrapMode: Text.Wrap
            color: dialog.theme.secondaryText
            text: "归并不改动本地文件。保留双方的歌单、收藏和历史，沿用 A 组的歌词、封面和外观设置。"
        }
        Label {
            Layout.fillWidth: true
            visible: !!text
            wrapMode: Text.Wrap
            textFormat: Text.PlainText
            color: dialog.theme.error
            text: dialog.errorText
        }
        RowLayout {
            Item { Layout.fillWidth: true }
            AppButton {
                id: cancel
                objectName: "cancelSourceMerge"
                theme: dialog.theme
                text: "取消"
                onClicked: dialog.close()
            }
            AppButton {
                objectName: "confirmSourceMerge"
                theme: dialog.theme
                enabled: !!dialog.pair && !!dialog.preferred && !!dialog.library && !dialog.library.isScanning
                text: "确认归并"
                selected: enabled
                implicitWidth: 108
                onClicked: {
                    if (dialog.library.safetyAction("merge", dialog.pair.key, dialog.pair.other, dialog.preferred))
                        dialog.close()
                    else
                        dialog.errorText = dialog.library.feedback || "音源已变化，请重新检查"
                }
            }
        }
    }
}
