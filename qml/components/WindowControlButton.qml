import QtQuick
import QtQuick.Controls

Button {
    id: control
    required property var theme
    readonly property var inkPalette: theme.interfaceStyle.headerInk
    property bool danger: false
    property string operation: "minimize"
    readonly property real visualTargetSize: theme.windowControlVisualSize

    implicitWidth: theme.windowControlHitWidth
    implicitHeight: theme.titleBarHeight
    hoverEnabled: true
    flat: true
    padding: 0

    readonly property color iconColor: control.hovered || control.pressed
                                        ? control.inkPalette.primaryText
                                        : control.inkPalette.secondaryText

    contentItem: Item {
        Item {
            id: icon
            anchors.centerIn: parent
            width: control.theme.windowControlIconSize
            height: control.theme.windowControlIconSize

            Rectangle {
                visible: control.operation === "minimize"
                anchors.horizontalCenter: parent.horizontalCenter
                anchors.verticalCenter: parent.verticalCenter
                width: parent.width
                height: 1.5
                radius: 0.75
                color: control.iconColor
            }

            Rectangle {
                visible: control.operation === "maximize"
                anchors.centerIn: parent
                width: parent.width - 1
                height: parent.height - 2
                color: "transparent"
                border.width: 1
                border.color: control.iconColor
            }

            Item {
                visible: control.operation === "restore"
                anchors.fill: parent
                Rectangle {
                    width: parent.width - 3
                    height: parent.height - 4
                    anchors.horizontalCenter: parent.horizontalCenter
                    anchors.verticalCenter: parent.verticalCenter
                    anchors.horizontalCenterOffset: 2
                    anchors.verticalCenterOffset: -2
                    color: "transparent"
                    border.width: 1
                    border.color: control.iconColor
                }
                Rectangle {
                    width: parent.width - 3
                    height: parent.height - 4
                    anchors.horizontalCenter: parent.horizontalCenter
                    anchors.verticalCenter: parent.verticalCenter
                    anchors.horizontalCenterOffset: -2
                    anchors.verticalCenterOffset: 2
                    color: "transparent"
                    border.width: 1
                    border.color: control.iconColor
                }
            }

            Item {
                visible: control.operation === "close"
                anchors.fill: parent
                Rectangle {
                    anchors.centerIn: parent
                    width: parent.width + 1
                    height: 1.5
                    radius: 0.75
                    rotation: 45
                    color: control.iconColor
                }
                Rectangle {
                    anchors.centerIn: parent
                    width: parent.width + 1
                    height: 1.5
                    radius: 0.75
                    rotation: -45
                    color: control.iconColor
                }
            }
        }
    }

    background: Item {
        Rectangle {
            id: visualSurface
            objectName: "windowControlVisualSurface"
            anchors.centerIn: parent
            width: Math.min(control.width, control.visualTargetSize)
            height: Math.min(control.height, control.visualTargetSize)
            radius: control.theme.windowControlRadius
            color: control.theme.glass ? control.inkPalette.interaction(control.hovered, control.pressed, false, control.danger, true)
                   : control.pressed
                   ? (control.danger
                      ? control.theme.dangerPressedSurface
                      : control.theme.selected)
                   : control.hovered
                     ? (control.danger
                        ? control.theme.errorSurface
                        : control.theme.hover)
                     : "transparent"
            // Mouse clicks leave activeFocus on a Button after release. visualFocus
            // limits the outline to keyboard focus navigation, so a completed
            // pointer click does not leave a persistent selection frame.
            border.width: control.visualFocus ? 1 : 0
            border.color: control.inkPalette.accent
        }
    }
}
