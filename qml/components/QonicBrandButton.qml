import QtQuick
import QtQuick.Controls

Button {
    id: brand
    objectName: "qonicBrandButton"
    required property var theme
    readonly property var inkPalette: theme.interfaceStyle.leftInk
    required property var navigation
    required property bool suspended
    required property bool expanded
    required property real progress
    signal activateMenu(bool keyboard)
    readonly property bool unread: !!navigation.unread
    readonly property color dotColor: navigation.unread === "special"
                                      ? theme.reminderBlue : theme.reminderGold
    readonly property bool glowing: pulse.running
    readonly property int hitPadding: theme.spaceSm
    readonly property real wordmarkWidth: signature.implicitWidth

    // Keep the original 29 DIP mark and wordmark together. The chevron
    // occupies the former 12 DIP spacer, with hit padding on either side.
    implicitWidth: wordmarkWidth + 12 + 2 * hitPadding
    implicitHeight: 41
    padding: 0
    horizontalPadding: 0
    focusPolicy: Qt.TabFocus
    hoverEnabled: true
    Accessible.name: "Qonic 主菜单"
    Accessible.description: unread ? "有未读提醒" : ""
    Accessible.expandable: true
    Accessible.expanded: expanded
    HoverHandler { cursorShape: Qt.PointingHandCursor }
    QonicTip {
        theme: brand.theme
        message: brand.Accessible.name
        requested: brand.hovered && !brand.down && !brand.expanded && brand.progress === 0
    }
    Keys.onShortcutOverride: event => {
        if ([Qt.Key_Return, Qt.Key_Enter, Qt.Key_Space].includes(event.key))
            event.accepted = true
    }
    onClicked: activateMenu(false)
    Keys.onReturnPressed: event => { if (!event.isAutoRepeat) activateMenu(true) }
    Keys.onEnterPressed: event => { if (!event.isAutoRepeat) activateMenu(true) }
    Keys.onSpacePressed: event => { if (!event.isAutoRepeat) activateMenu(true) }

    background: Rectangle {
        radius: brand.theme.buttonRadius
        color: brand.down ? brand.theme.lightWash(.18)
             : brand.expanded ? brand.theme.lightWash(.135)
             : brand.hovered ? brand.theme.lightWash(.09) : "transparent"
        border.width: brand.visualFocus ? 1 : 0
        border.color: brand.inkPalette.accent
        Behavior on color { ColorAnimation { duration: brand.theme.feedbackMs } }
    }
    contentItem: Item {
        Row {
            id: signature
            x: brand.hitPadding
            anchors.verticalCenter: parent.verticalCenter
            spacing: 9
            Glyph {
                id: logo
                kind: "brand"
                ink: brand.theme.mint
                width: 29
                height: width
                Rectangle {
                    id: dot
                    objectName: "qonicUnreadDot"
                    visible: brand.unread
                    x: logo.width - 6
                    y: 0
                    width: 5
                    height: width
                    radius: width / 2
                    color: brand.dotColor
                    Rectangle {
                        id: halo
                        anchors.centerIn: parent
                        visible: pulse.running
                        width: 22
                        height: width
                        radius: width / 2
                        color: "transparent"
                        border.width: 2
                        Rectangle {
                            anchors.centerIn: parent
                            width: parent.width * .8
                            height: width
                            radius: width / 2
                            color: parent.border.color
                            opacity: .34
                        }
                        ParallelAnimation {
                            id: pulse
                            NumberAnimation { target: halo; property: "scale"; from: .4; to: 1.35; duration: 580; easing.type: Easing.OutCubic }
                            NumberAnimation { target: halo; property: "opacity"; from: .9; to: 0; duration: 580; easing.type: Easing.InQuad }
                        }
                    }
                }
            }
            Label {
                anchors.verticalCenter: parent.verticalCenter
                text: "Qonic"
                font.pixelSize: 20
                font.weight: Font.Bold
                font.letterSpacing: 0.4
                color: brand.inkPalette.primaryText
            }
        }
        Glyph {
            objectName: "qonicChevron"
            anchors.left: signature.right
            anchors.leftMargin: 3
            anchors.verticalCenter: parent.verticalCenter
            width: 13
            height: width
            rotation: 180 * brand.progress
            ink: brand.expanded || brand.hovered ? brand.inkPalette.primaryText : brand.inkPalette.secondaryText
            kind: "down"
        }
    }
    readonly property bool allowPulse: enabled && visible && !suspended && !theme.reduced && unread
    onAllowPulseChanged: if (!allowPulse) pulse.stop()
    Connections {
        target: brand.navigation
        function onReminder(hidden) {
            if (!brand.allowPulse) return
            halo.border.color = hidden ? brand.theme.reminderBlue : brand.theme.reminderGold
            pulse.restart()
        }
    }
}
