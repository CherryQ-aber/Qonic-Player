import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

ColumnLayout {
    id: root
    required property var library
    required property var settings
    required property var theme
    signal appearanceRequested()
    readonly property var state: library.songResources || ({})
    spacing: 9
    Layout.fillWidth: true
    SongFilePicker { id: picker; library: root.library }

    Label {
        Layout.fillWidth: true
        text: root.state.title || ""
        textFormat: Text.PlainText
        font.pixelSize: 17
        font.weight: Font.DemiBold
        color: root.theme.primaryText
        elide: Text.ElideRight
    }
    Label {
        visible: !root.state.indexed
        Layout.fillWidth: true
        wrapMode: Text.Wrap
        text: "加入音乐库后可指定歌词、封面和单曲外观。"
        color: root.theme.secondaryText
    }
    AppButton {
        visible: !root.state.indexed && !!root.state.file
        theme: root.theme
        text: "加入音乐库"
        implicitWidth: 112
        onClicked: root.library.importFiles([root.state.file])
    }
    Repeater {
        model: ["lyrics", "cover"]
        delegate: ColumnLayout {
            id: resource
            required property string modelData
            readonly property bool lyrics: modelData === "lyrics"
            readonly property string name: lyrics ? "歌词" : "封面"
            readonly property string linked: root.state[modelData] || ""
            readonly property bool failed: !!root.state[modelData + "Error"]
            readonly property string path: linked || (lyrics ? root.state.lyricsPath || "" : "")
            Layout.fillWidth: true
            spacing: 4
            Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: root.theme.hairline }
            RowLayout {
                Layout.fillWidth: true
                Label {
                    text: resource.name
                    font.weight: Font.DemiBold
                    color: root.theme.primaryText
                    Layout.preferredWidth: 48
                }
                Label {
                    text: root.state[resource.modelData + "Source"] || "—"
                    color: resource.failed ? root.theme.error : root.theme.accent
                    Layout.fillWidth: true
                    elide: Text.ElideRight
                }
                AppButton {
                    objectName: "pick-" + resource.modelData
                    visible: !!root.state.indexed
                    text: resource.linked ? "更换" : "指定文件"
                    theme: root.theme
                    enabled: !root.state.editing
                    onClicked: picker.choose(root.state.trackId, resource.modelData)
                }
                AppButton {
                    visible: !!resource.linked
                    objectName: "unlink-" + resource.modelData
                    quiet: true
                    theme: root.theme
                    text: "恢复自动"
                    enabled: !root.state.editing
                    onClicked: root.library.setSongFile(root.state.trackId, resource.modelData, "")
                }
            }
            Label {
                visible: resource.path.length > 0
                Layout.fillWidth: true
                textFormat: Text.PlainText
                text: resource.path
                elide: Text.ElideMiddle
                color: root.theme.secondaryText
                font.pixelSize: 12
                HoverHandler { id: pathHover }
                QonicTip { theme: root.theme; message: parent.text; requested: pathHover.hovered && parent.truncated }
            }
            Label {
                Layout.fillWidth: true
                visible: resource.failed || (resource.lyrics && !!root.state.needsSync)
                wrapMode: Text.Wrap
                text: resource.failed ? "关联文件不可用，暂用自动读取。原关联已保留。"
                    : "此音源尚未确认歌词时间轴，当前仅显示文本。"
                color: resource.failed ? root.theme.error : "#ffad54"
            }
            AppButton {
                visible: resource.lyrics && !!root.state.needsSync
                theme: root.theme
                text: "此音源使用歌词时间轴"
                implicitWidth: 185
                enabled: !root.state.editing
                onClicked: root.library.setSongFile(root.state.trackId,"sync","")
            }
        }
    }
    Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: root.theme.hairline }
    RowLayout {
        visible: !!root.state.indexed
        Label {
            Layout.fillWidth: true
            color: root.theme.primaryText
            text: "单曲外观"
            font.weight: Font.DemiBold
        }
        AppButton {
            objectName: "editSongAppearance"
            theme: root.theme
            glyph: "visual"
            implicitWidth: 155
            text: root.settings.songOverrideCount ? "已覆盖 " + root.settings.songOverrideCount + " 项" : "跟随全局"
            onClicked: root.appearanceRequested()
        }
    }
    AppButton {
        objectName: "reloadSongFiles"
        theme: root.theme
        text: root.state.editing ? "正在关联…" : "重新读取歌词与封面"
        Layout.fillWidth: true
        enabled: !root.state.editing
        onClicked: root.library.reloadSongFiles()
    }
    Label {
        Layout.fillWidth: true
        text: "当前音源"
        color: root.theme.accent
        font.weight: Font.DemiBold
        Layout.topMargin: 5
    }
    Label {
        Layout.fillWidth: true
        text: root.state.file || ""
        textFormat: Text.PlainText
        wrapMode: Text.WrapAnywhere
        color: root.theme.secondaryText
        font.pixelSize: 12
    }
    Label {
        visible: sources.count > 0
        text: root.library.libraryMode === "safe" ? "归并音源 · 默认选择在下次加载时生效" : "归并音源 · 常规模式下各自播放"
        color: root.theme.accent
        wrapMode: Text.Wrap
        Layout.fillWidth: true
    }
    Repeater {
        id: sources
        model: root.state.sources || []
        delegate: RowLayout {
            required property var modelData
            Layout.fillWidth: true
            Label {
                Layout.fillWidth: true
                textFormat: Text.PlainText
                text: parent.modelData.path
                elide: Text.ElideMiddle
                color: root.theme.secondaryText
                HoverHandler { id: over }
                QonicTip { theme: root.theme; message: parent.text; requested: over.hovered && parent.truncated }
            }
            AppButton {
                text: parent.modelData.preferred ? "默认音源" : "设为默认"
                enabled: !parent.modelData.preferred && parent.modelData.ready && !root.library.isScanning
                    && root.library.libraryMode === "safe"
                theme: root.theme
                onClicked: root.library.safetyAction("default",parent.modelData.key,"")
            }
        }
    }
}
