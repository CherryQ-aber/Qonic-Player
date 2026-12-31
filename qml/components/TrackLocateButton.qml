import QtQuick

AppButton {
    id: locateButton
    required property var view
    required property bool hasGrip
    property bool reserveHeart: false
    z: 5
    anchors.right: parent.right
    anchors.bottom: parent.bottom
    // Match the row layout and leave a gap before the full grip hit area.
    readonly property real rowGap: view.safeContentWidth < theme.libraryTrackStatusThreshold ? theme.spaceSm : theme.spaceMd
    anchors.rightMargin: view.scrollBarGutter + locateButton.theme.spaceXs
        + locateButton.theme.libraryTrackMoreSize + rowGap
        + (hasGrip ? locateButton.theme.libraryTrackGripSize + 6 : locateButton.theme.libraryTrackFavoriteSize)
        + (reserveHeart ? (hasGrip ? rowGap + theme.libraryTrackFavoriteSize : 6) : 0)
    anchors.bottomMargin: 12
    width: 40
    height: 40
    visible: view.visible
    glyph: "locate"
    iconOnly: true
    text: "定位当前播放歌曲"
    Accessible.name: text
    QonicTip { message: parent.text; theme: locateButton.theme; requested: parent.hovered }
    background: Rectangle {
        radius: width / 2
        color: locateButton.pressed ? Qt.tint(locateButton.theme.input, locateButton.theme.pressed)
              : locateButton.hovered ? Qt.tint(locateButton.theme.input, locateButton.theme.hover)
              : locateButton.theme.input
        border.width: locateButton.visualFocus ? 2 : 1
        border.color: locateButton.visualFocus ? locateButton.theme.accent : locateButton.theme.border
    }
}
