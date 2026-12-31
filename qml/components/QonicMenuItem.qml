import QtQuick
import QtQuick.Controls

MenuItem {
    id: control
    required property var theme
    property string glyph: ""
    property string sourceIcon: ""
    property string detailHint: ""
    readonly property string effectiveGlyph: glyph || (subMenu ? subMenu.glyph : "")
    property color textColor: theme.primaryText

    implicitWidth: 238
    implicitHeight: visible ? 36 : 0
    leftPadding: theme.spaceMd
    rightPadding: subMenu ? 36 : theme.spaceLg

    arrow: Glyph {
        visible: !!control.subMenu
        width: 15
        height: 15
        x: control.width - width - control.leftPadding
        y: Math.round((control.height - height) / 2)
        kind: "down"
        rotation: -90
        ink: control.theme ? (control.enabled ? control.theme.secondaryText : control.theme.disabledText) : "transparent"
    }

    QonicTip {
        message: control.detailHint || control.text
        theme: control.theme
        requested: control.hovered && (caption.truncated || !!control.detailHint)
    }
    contentItem: Text {
        id: caption
        text: control.text
        textFormat: Text.PlainText
        leftPadding: control.effectiveGlyph || control.sourceIcon ? 27 : 0
        Loader {
            anchors.left: parent.left
            anchors.verticalCenter: parent.verticalCenter
            active: !!control.sourceIcon
            sourceComponent: Image {
                source: control.sourceIcon
                width: 18
                height: 18
                sourceSize: Qt.size(36, 36)
                fillMode: Image.PreserveAspectFit
            }
        }
        Loader {
            anchors.left: parent.left
            anchors.verticalCenter: parent.verticalCenter
            active: !!control.effectiveGlyph
            sourceComponent: Glyph {
                objectName: "menuGlyph"
                width: 17
                height: 17
                kind: control.effectiveGlyph
                ink: caption.color
            }
        }
        color: control.enabled ? control.textColor : control.theme.disabledText
        font.pixelSize: control.theme.typeControl
        verticalAlignment: Text.AlignVCenter
        elide: Text.ElideRight
    }

    background: Rectangle {
        radius: control.theme.controlRadius
        color: !control.enabled ? "transparent"
               : control.theme.glass ? control.theme.interaction(control.highlighted, control.pressed, false, false, true)
               : control.pressed ? control.theme.pressed
               : control.highlighted ? control.theme.hover : "transparent"
        border.width: control.visualFocus ? 1 : 0
        border.color: control.theme.accent
    }
}
