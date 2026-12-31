pragma ComponentBehavior: Bound
import QtQuick
import QtQuick.Controls

Rectangle {
    id: tabs
    required property var theme
    required property var settings
    readonly property var choices: ["auto", "adaptive", "dark"]
    readonly property int current: Math.max(0, choices.indexOf(settings.barTint))
    readonly property real cell: Math.max(1, (width - 6) / choices.length)
    property bool saveFailed: false
    implicitWidth: 288
    implicitHeight: 36
    radius: height / 2
    color: theme.well
    border.color: theme.hairline
    enabled: settings.interfaceAppearance === "softGlass"
    opacity: enabled ? 1 : .48

    function choose(index: int, keyboard: bool) {
        if (!enabled || index < 0 || index >= choices.length) return
        saveFailed = index !== current && !settings.setBarTint(choices[index])
        if (keyboard) buttons.itemAt(index).forceActiveFocus(Qt.TabFocusReason)
    }
    Keys.onShortcutOverride: event => {
        if (event.key === Qt.Key_Space && !event.modifiers) event.accepted = true
    }
    Rectangle {
        id: thumb
        x: 3 + tabs.cell * (drag.active ? drag.targetIndex : tabs.current)
        y: 3
        width: tabs.cell
        height: parent.height - 6
        radius: height / 2
        color: tabs.theme.accentFill
        border.width: tabs.theme.interfaceStyle.darkButton ? 1 : 0
        border.color: tabs.theme.secondaryText
        Behavior on x {
            enabled: tabs.visible && !tabs.theme.reduced
            NumberAnimation { duration: 180; easing.type: Easing.OutCubic }
        }
    }
    Repeater {
        id: buttons
        model: tabs.choices
        AbstractButton {
            id: option
            required property int index
            required property string modelData
            objectName: "barTint" + modelData[0].toUpperCase() + modelData.slice(1)
            readonly property bool selected: tabs.current === index
            text: ["自动", "随景白", "原版黑蓝"][index]
            x: 3 + tabs.cell * index
            width: tabs.cell
            height: tabs.height
            hoverEnabled: true
            Accessible.name: text
            Accessible.role: Accessible.RadioButton
            Accessible.checkable: true
            Accessible.checked: selected
            onClicked: tabs.choose(index, false)
            Keys.onLeftPressed: tabs.choose(index - 1, true)
            Keys.onRightPressed: tabs.choose(index + 1, true)
            background: Rectangle {
                radius: height / 2
                color: "transparent"
                border.width: option.visualFocus ? 1 : 0
                border.color: tabs.theme.accent
            }
            contentItem: Label {
                text: option.text
                horizontalAlignment: Text.AlignHCenter
                verticalAlignment: Text.AlignVCenter
                color: Math.abs(thumb.x - option.x) <= tabs.cell / 2 ? tabs.theme.accentInk
                       : option.hovered ? tabs.theme.primaryText : tabs.theme.secondaryText
                font.pixelSize: tabs.theme.typeControl
                font.weight: option.selected ? Font.DemiBold : Font.Medium
            }
        }
    }
    DragHandler {
        id: drag
        target: null
        yAxis.enabled: false
        property int targetIndex: 0
        onActiveTranslationChanged: if (active)
            targetIndex = Math.max(0, Math.min(tabs.choices.length - 1, Math.floor((centroid.position.x - 3) / tabs.cell)))
        onActiveChanged: {
            if (active) targetIndex = tabs.current
            else tabs.choose(targetIndex, false)
        }
    }
}
