import QtQuick

AppButton {
    id: play
    text: "播放全部"
    glyph: "play"
    implicitWidth: 108
    textColor: enabled ? theme.accentInk : theme.disabledText
    background: Rectangle {
        radius: play.theme.buttonRadius
        color: !play.enabled ? play.theme.disabledSurface
             : play.down ? Qt.darker(play.theme.accentFill, 1.08)
             : play.hovered ? Qt.lighter(play.theme.accentFill, 1.08) : play.theme.accentFill
        border.color: play.theme.primaryText
        border.width: play.visualFocus || (play.enabled && play.theme.interfaceStyle.darkButton) ? 1 : 0
    }
}
