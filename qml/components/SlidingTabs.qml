import QtQuick
import QtQuick.Controls

Rectangle {
    id: root
    required property var theme
    required property bool rightSelected
    required property string leftText
    required property string rightText
    required property string leftName
    required property string rightName
    property bool rightEnabled: true
    property bool rightDropdown: false
    property string rightHint: ""
    property color rightColor: theme.accentFill
    property color rightInk: theme.accentInk
    signal requested(bool right)
    implicitWidth: 184
    implicitHeight: 34
    radius: height / 2
    color: theme.well
    border.width: 1
    border.color: theme.hairline
    readonly property bool optionFocused: leftButton.activeFocus || rightButton.activeFocus
    readonly property real travel: Math.max(0, (width - 6) / 2)
    readonly property real shift: drag.active ? drag.activeTranslation.x : 0

    Rectangle {
        id: thumb
        objectName: root.objectName + "Thumb"
        // Animate selection independently of the width of the surrounding layout.
        property real fraction: Math.max(0, Math.min(1, (root.rightSelected ? 1 : 0)
                                              + (root.travel > 0 ? root.shift / root.travel : 0)))
        x: 3 + root.travel * fraction
        y: 3
        width: root.travel
        height: parent.height - 6
        radius: height / 2
        color: root.theme.mixedColor(root.theme.accentFill, root.rightColor, fraction)
        border.width: root.theme.interfaceStyle.darkButton && Qt.colorEqual(color, root.theme.accentFill) ? 1 : 0
        border.color: root.theme.secondaryText
        Behavior on fraction {
            enabled: !drag.active && !root.theme.reduced && root.visible
            NumberAnimation { duration: 225; easing.type: Easing.OutCubic }
        }
    }
    DragHandler {
        id: drag
        enabled: root.rightEnabled || root.rightSelected
        target: null
        yAxis.enabled: false
        property real distance: 0
        onActiveTranslationChanged: if (active && activeTranslation.x !== 0) distance = activeTranslation.x
        onActiveChanged: {
            if (active) distance = 0
            else if (Math.abs(distance) >= 18 && (distance < 0 || root.rightEnabled))
                root.requested(distance > 0)
        }
    }
    component Option: AbstractButton {
        required property bool rightSide
        readonly property bool selected: root.rightSelected === rightSide
        x: 3 + (rightSide ? root.travel : 0)
        width: root.travel
        height: root.height
        enabled: !rightSide || root.rightEnabled
        hoverEnabled: true
        Accessible.name: text
        Accessible.role: Accessible.RadioButton
        Accessible.checkable: true
        Accessible.checked: selected
        onClicked: root.requested(rightSide)
        Keys.onLeftPressed: { leftButton.forceActiveFocus(); root.requested(false) }
        Keys.onRightPressed: {
            if (!root.rightEnabled) return
            rightButton.forceActiveFocus()
            root.requested(true)
        }
        background: Rectangle {
            radius: height / 2
            color: "transparent"
            border.width: parent.visualFocus ? 1 : 0
            border.color: root.theme.accent
        }
        contentItem: Label {
            text: parent.text
            textFormat: Text.PlainText
            rightPadding: parent.rightSide && root.rightDropdown ? 17 : 0
            leftPadding: rightPadding ? 6 : 0
            Glyph {
                visible: parent.rightPadding > 0
                anchors.right: parent.right
                anchors.rightMargin: 5
                anchors.verticalCenter: parent.verticalCenter
                width: 12
                height: 12
                kind: "down"
                ink: parent.color
            }
            horizontalAlignment: Text.AlignHCenter
            verticalAlignment: Text.AlignVCenter
            color: !parent.enabled && !parent.selected ? root.theme.disabledText
                   : (thumb.fraction > 0.5) === parent.rightSide
                   ? (parent.rightSide ? root.rightInk : root.theme.accentInk)
                   : parent.hovered ? root.theme.primaryText : root.theme.secondaryText
            font.pixelSize: root.theme.typeControl
            elide: Text.ElideRight
            font.weight: parent.selected ? Font.DemiBold : Font.Medium
        }
    }
    Option { id: leftButton; objectName: root.leftName; text: root.leftText; rightSide: false }
    Option { id: rightButton; objectName: root.rightName; text: root.rightText; rightSide: true }
    Item {
        anchors.fill: rightButton
        visible: root.rightHint.length > 0
        HoverHandler { id: hintHover }
        QonicTip { theme: root.theme; requested: hintHover.hovered; message: root.rightHint }
    }
}
