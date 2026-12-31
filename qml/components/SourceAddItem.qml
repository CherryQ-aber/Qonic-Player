import QtQuick

QonicMenuItem {
    id: action
    readonly property var sourceAccount: typeof externalCatalog !== "undefined" && externalCatalog && externalCatalog.musicSources ? externalCatalog.musicSources.platform : null
    required property var record
    property string editSource: "unknown"
    property var edits: sourceAccount && sourceAccount.edits || null
    readonly property string key: record && (record.previewKey || record.recordingKey || record.trackId) || ""
    visible: !!edits && !!sourceAccount && key.startsWith("provider:" + sourceAccount.sourceId + ":")
    enabled: visible && record.known !== false
    glyph: "playlistAdd"
    text: "添加到来源歌单"
    onTriggered: if (enabled) edits.openPicker(key, record.title || "", record.artist || "", editSource)
}
