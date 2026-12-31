import QtQuick

// Only confirmed membership changes the fill. These actions never touch local favorites.
Loader {
    id: heart
    required property var theme
    required property string trackKey
    property string editSource: "unknown"
    property var catalog: typeof externalCatalog !== "undefined" && externalCatalog && externalCatalog.musicSources ? externalCatalog.musicSources.platform : null
    readonly property bool online: !!catalog && !!catalog.likes && trackKey.startsWith("provider:" + catalog.sourceId + ":")
    readonly property var likes: online && catalog ? catalog.likes || null : null
    readonly property string membership: likes && likes.revision ? likes.state(trackKey) : "unknown"
    readonly property var edits: online && catalog ? catalog.edits || null : null
    readonly property string status: edits && edits.revision ? edits.heartStatus(trackKey) : "idle"
    readonly property bool busy: status === "submitting" || status === "checking"
    readonly property string description: !edits || !edits.signed ? "登录后可以喜欢歌曲"
            : busy ? (status === "checking" ? "正在核对喜欢状态" : "正在同步喜欢状态")
            : status === "unknown" ? "结果待确认，点击重新核对"
            : membership === "liked" ? "取消喜欢这首歌曲"
            : membership === "unliked" ? "加入「我喜欢的音乐」" : "暂时无法确认喜欢状态，请刷新"
    readonly property bool hovered: !!item && item.hovered
    property bool showGlyphs: true
    width: 20
    height: 20
    visible: online
    active: visible && online && showGlyphs
    Accessible.role: Accessible.Button
    Accessible.name: active ? description : ""
    Accessible.onPressAction: activate()
    activeFocusOnTab: active
    function activate() {
        if (active && !busy && edits) edits.toggleLike(trackKey, membership, editSource)
    }
    Keys.onSpacePressed: event => { if (!event.isAutoRepeat) activate() }
    Keys.onReturnPressed: event => { if (!event.isAutoRepeat) activate() }
    sourceComponent: Glyph {
        id: icon
        readonly property bool hovered: over.containsMouse
        kind: heart.membership === "liked" ? "favoriteFilled" : "favorites"
        ink: heart.membership === "liked" ? heart.theme.likedHeart
             : hovered || heart.activeFocus ? heart.theme.accent : heart.theme.mutedText
        scale: over.pressed ? .85 : hovered ? 1.08 : 1
        Behavior on scale { enabled: !heart.theme.reduced; NumberAnimation { duration: 120 } }
        Behavior on ink { enabled: !heart.theme.reduced; ColorAnimation { duration: 160 } }
        opacity: heart.busy ? .48 : 1
        SequentialAnimation on opacity {
            running: heart.busy && heart.visible && !heart.theme.reduced
            loops: Animation.Infinite
            NumberAnimation { to: .42; duration: 500 }
            NumberAnimation { to: 1; duration: 500 }
            onStopped: icon.opacity = Qt.binding(() => heart.busy ? .48 : 1)
        }
        MouseArea {
            id: over
            anchors.fill: parent
            anchors.margins: -2
            hoverEnabled: true
            cursorShape: heart.busy ? Qt.BusyCursor : Qt.PointingHandCursor
            property string pressedKey
            property string before
            onPressed: {
                pressedKey = !heart.busy ? heart.trackKey : ""
                before = heart.membership
            }
            onClicked: if (pressedKey && pressedKey === heart.trackKey && before === heart.membership) heart.activate()
            onDoubleClicked: mouse => { mouse.accepted = true }
        }
        QonicTip { theme: heart.theme; message: heart.description; requested: over.containsMouse }
    }
}
