import QtQuick

// This control refers to a playlist, never to a song or a queue action.
AppButton {
    id: button
    readonly property var sourceAccount: typeof externalCatalog !== "undefined" && externalCatalog && externalCatalog.musicSources ? externalCatalog.musicSources.platform : null
    required property string playlistKey
    property var edits: sourceAccount && sourceAccount.edits || null
    property bool available: true
    readonly property string status: edits && playlistKey && edits.revision >= 0
                                     ? edits.subscription(playlistKey) : ""
    readonly property bool saved: status === "saved"
    readonly property bool busy: status === "submitting" || status === "checking"
    visible: available && !!status
    selected: saved
    quiet: true
    glyph: busy || status === "unknown" ? "refresh" : saved ? "check" : "playlistAdd"
    text: status === "unknown" ? "重新核对" : busy ? "处理中" : saved ? "已收藏" : "收藏歌单"
    Accessible.name: saved ? "取消收藏歌单" : status === "login" ? "登录后收藏歌单" : text
    implicitWidth: iconOnly ? 32 : 115
    implicitHeight: 32
    // The press and release must refer to the same row, even in a recycled list.
    property string target
    property string before
    onPressed: { target = playlistKey; before = status }
    onClicked: if (target === playlistKey && before === status && !busy) edits.requestSubscription(target, before)
    QonicTip { theme: button.theme; message: button.Accessible.name; requested: button.hovered }
}
