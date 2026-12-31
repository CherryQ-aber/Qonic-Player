import QtQuick
import QtQuick.Controls
import QtQuick.Dialogs
import QtQuick.Layouts

ColumnLayout {
    id: root
    required property var theme
    required property var library
    property bool settings: false
    property bool toolbar: false
    function openReview() { panel.open() }
    readonly property string mode: library && library.libraryMode !== undefined ? library.libraryMode : "standard"
    readonly property bool explain: settings || mode === ""
    Layout.fillWidth: true
    visible: !!library && (explain || (mode === "safe" && !toolbar))
    Label {
        visible: root.explain
        Layout.fillWidth: true
        wrapMode: Text.Wrap
        color: root.theme.secondaryText
        text: root.mode === "" ? "选择管理方式，可随时在设置中切换。常规模式按文件夹管理，安全模式追踪迁移、丢失和重复音源。"
              : root.mode === "safe" ? "正在保护歌曲身份。切换至常规后保留关联，分开展示音源，停止迁移保护与回退。"
              : "按文件夹管理。开启安全模式将后台核对歌曲身份、文件位置和重复音源。"
    }
    RowLayout {
        enabled: !!root.library && !root.library.isScanning
        AppButton {
            visible: root.explain
            theme: root.theme
            glyph: "folders"
            implicitWidth: 114
            selected: root.mode === "standard"
            text: "常规模式"
            onClicked: root.library.chooseLibraryMode("standard")
        }
        SafetyButton {
            visible: root.explain
            theme: root.theme
            library: root.library
            selected: root.mode === "safe"
            implicitWidth: 142
            text: "歌曲安全模式"
            objectName: "enableMusicSafety"
            onClicked: root.library.chooseLibraryMode("safe")
        }
        SafetyButton {
            visible: root.mode !== ""
            library: root.library
            theme: root.theme
            implicitWidth: 112
            quiet: true
            objectName: "openMusicSafety"
            onClicked: panel.open()
        }
    }
    Popup {
        id: panel
        parent: Overlay.overlay
        anchors.centerIn: parent
        width: Math.min(952, parent.width - 56)
        height: Math.min(684, parent.height - 56)
        modal: true
        focus: true
        padding: 24
        // Standard libraries offer manual comparison without waking identity management.
        property bool manual: false
        readonly property bool showingCopies: manual || root.mode === "standard"
        property var report: ({})
        property string filter: ""
        property var selectedKeys: []
        readonly property var selectedSet: new Set(selectedKeys)
        readonly property bool paired: !!section && ["exact", "similar"].includes(section.code)
        readonly property var eligible: section && section.code !== "member" && !paired
            ? section.entries.filter(e => e.key && e.kind !== "diagnostic").map(e => e.key) : []
        readonly property bool allSelected: eligible.length > 0 && eligible.every(k => selectedSet.has(k))
        // A physical file can occur in several pairs. Share one selection per ID.
        function toggle(keys, selected) {
            const updated = new Set(selectedKeys)
            for (const key of keys) {
                if (selected) updated.add(key)
                else updated.delete(key)
            }
            selectedKeys = Array.from(updated)
        }
        onFilterChanged: selectedKeys = []
        onClosed: {
            manual = false
            selectedKeys = []
            merge.close()
        }
        readonly property var sections: report.sections || []
        readonly property var section: sections.find(x => x.code === filter) || sections[0] || null
        function shade(code) {
            if (["missing","failed"].includes(code)) return root.theme.error
            if (["changed","similar"].includes(code)) return "#edbb70"
            if (code === "member") return root.theme.accent
            return "#94c4ea"
        }
        function refresh() {
            selectedKeys = []
            report = root.mode === "safe" && root.library ? root.library.safetyReview() : ({})
            filter = section ? section.code : ""
        }
        property string lastAction: ""
        onOpened: {
            lastAction = ""
            refresh()
        }
        background: PopupSurface { paletteTheme: root.theme; radius: 18 }
        Connections {
            target: panel.visible ? root.library : null
            ignoreUnknownSignals: true
            function onLibraryChanged() {
                merge.close()
                panel.refresh()
            }
            function onScanStateChanged() {
                if (root.library.isScanning) merge.close()
            }
            function onSongRemovalFinished(message) { panel.lastAction = message }
        }
        contentItem: ColumnLayout {
            spacing: 12
            RowLayout {
                AppButton {
                    objectName: "backToSafety"
                    visible: panel.manual
                    text: "返回安全检查"
                    theme: root.theme
                    glyph: "back"
                    iconOnly: true
                    implicitWidth: implicitHeight
                    quiet: true
                    Accessible.name: text
                    QonicTip { message: parent.text; theme: root.theme }
                    onClicked: panel.manual = false
                }
                Label {
                    text: panel.manual ? "手动查重" : panel.showingCopies ? "音乐库安全检查 · 手动查重" : "音乐库安全检查"
                    color: root.theme.primaryText
                    font.pixelSize: 21
                    font.bold: true
                }
                Label {
                    Layout.fillWidth: true
                    Layout.leftMargin: 12
                    elide: Text.ElideRight
                    color: root.theme.secondaryText
                    text: panel.showingCopies ? "" : root.library && root.library.isScanning ? root.library.scanStatus
                          : panel.lastAction || panel.report.scan || ""
                    textFormat: Text.PlainText
                    HoverHandler { id: messageHover }
                    QonicTip { message: parent.text; theme: root.theme; requested: messageHover.hovered && parent.truncated }
                }
                AppButton {
                    objectName: "openCopies"
                    visible: !panel.showingCopies
                    theme: root.theme
                    glyph: "copies"
                    implicitWidth: 112
                    text: "手动查重"
                    QonicTip { message: "仅查找并临时折叠内容完全相同的文件"; theme: root.theme }
                    onClicked: panel.manual = true
                }
                AppButton {
                    visible: !panel.showingCopies
                    theme: root.theme
                    enabled: !!root.library && !root.library.removingSongs
                    text: root.library && root.library.removingSongs ? "处理中"
                         : root.library && root.library.isScanning ? "取消检查" : "重新检查"
                    onClicked: {
                        panel.lastAction = ""
                        if (root.library.isScanning) root.library.cancelScan()
                        else root.library.rescan()
                    }
                }
                AppButton {
                    objectName: "closeSafetyReview"
                    theme: root.theme
                    glyph: "close"
                    text: "关闭"
                    Accessible.name: "关闭音乐库安全检查"
                    onClicked: panel.close()
                }
            }
            Rectangle { Layout.fillWidth: true; implicitHeight: 1; color: root.theme.border }
            ColumnLayout {
                objectName: "copyManager"
                visible: panel.showingCopies
                Layout.fillWidth: true
                Layout.fillHeight: true
                spacing: 12
                Label {
                    text: "仅本次会话折叠歌曲列表中的相同文件。歌单、收藏与源文件保持原样。"
                    color: root.theme.secondaryText
                }
                RowLayout {
                    Label {
                        Layout.fillWidth: true
                        text: root.library ? root.library.copyStatus || "" : ""
                        wrapMode: Text.Wrap
                        color: root.theme.accent
                    }
                    AppButton {
                        objectName: "foldCopies"
                        visible: copyList.count > 0
                        text: root.library && root.library.copiesFolded ? "显示全部" : "折叠副本"
                        theme: root.theme
                        onClicked: root.library.toggleCopies()
                    }
                    AppButton {
                        objectName: "scanCopies"
                        enabled: !!root.library && !root.library.isScanning
                        text: root.library && root.library.comparingCopies ? "取消检查" : "检查文件"
                        theme: root.theme
                        onClicked: root.library.checkCopies()
                    }
                }
                ListView {
                    id: copyList
                    clip: true
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    model: visible && root.library ? root.library.copyRows || [] : []
                    ScrollBar.vertical: QonicScrollBar { theme: root.theme }
                    delegate: Rectangle {
                        required property var modelData
                        width: copyList.width - 14
                        height: Math.max(42, pathLabel.implicitHeight + 16)
                        radius: 8
                        color: modelData.group % 2 ? root.theme.input : "transparent"
                        Label {
                            x: 10
                            anchors.verticalCenter: parent.verticalCenter
                            text: modelData.group + "  ·  " + modelData.role
                            color: root.theme.accent
                        }
                        Label {
                            id: pathLabel
                            x: 124
                            width: parent.width - x - 10
                            anchors.verticalCenter: parent.verticalCenter
                            wrapMode: Text.WrapAnywhere
                            textFormat: Text.PlainText
                            text: modelData.path
                            color: root.theme.primaryText
                        }
                    }
                }
            }
            RowLayout {
                Layout.fillWidth: true
                Layout.fillHeight: true
                visible: !panel.showingCopies && !!panel.section
                spacing: 20
                ColumnLayout {
                    Layout.minimumWidth: 184
                    Layout.maximumWidth: 184
                    Layout.alignment: Qt.AlignTop
                    spacing: 6
                    Repeater {
                        model: panel.sections
                        AppButton {
                            id: tab
                            required property var modelData
                            objectName: "safety-" + modelData.code
                            Layout.fillWidth: true
                            implicitHeight: 44
                            selected: panel.filter === modelData.code
                            quiet: !selected
                            theme: root.theme
                            text: modelData.label
                            Accessible.name: text + " " + modelData.entries.length
                            onClicked: panel.filter = modelData.code
                            contentItem: RowLayout {
                                Glyph { Layout.leftMargin: 12; kind: tab.modelData.icon; ink: panel.shade(tab.modelData.code) }
                                Label { Layout.fillWidth: true; text: tab.text; color: tab.foreground }
                                Label { Layout.rightMargin: 12; text: tab.modelData.entries.length; color: tab.foreground }
                            }
                        }
                    }
                }
                Rectangle { Layout.fillHeight: true; implicitWidth: 1; color: root.theme.border }
                ColumnLayout {
                    Layout.fillWidth: true
                    Layout.fillHeight: true
                    spacing: 10
                    RowLayout {
                        Label {
                            Layout.fillWidth: true
                            color: root.theme.secondaryText
                            wrapMode: Text.Wrap
                            text: panel.section ? panel.section.reason : ""
                        }
                        AppButton {
                            theme: root.theme
                            implicitWidth: 160
                            visible: panel.report.pairs > 1 && ["similar","exact"].includes(panel.filter)
                            enabled: !!root.library && !root.library.isScanning
                            text: "候选全部保持独立"
                            quiet: true
                            onClicked: confirm.ask("allIndependent", {key:"",other:""},
                                "将全部分类中的 " + panel.report.pairs + " 对候选记为独立？内容不变时不再提示。")
                        }
                    }
                    RowLayout {
                        visible: panel.paired || panel.eligible.length > 0
                        enabled: !!root.library && !root.library.isScanning
                        spacing: 8
                        Repeater {
                            model: panel.paired ? ["A", "B"] : []
                            AppButton {
                                required property int index
                                required property string modelData
                                readonly property var keys: panel.paired
                                    ? panel.section.entries.map(e => e.sources[index].key) : []
                                objectName: "selectSafety" + modelData
                                theme: root.theme
                                implicitWidth: 96
                                selected: keys.length > 0 && keys.every(k => panel.selectedSet.has(k))
                                text: (selected ? "取消全选 " : "全选 ") + modelData
                                onClicked: panel.toggle(keys, !selected)
                            }
                        }
                        AppButton {
                            objectName: "selectSafetySection"
                            visible: panel.eligible.length > 0
                            theme: root.theme
                            implicitWidth: 112
                            text: panel.allSelected ? "取消本类全选" : "全选本类"
                            onClicked: panel.toggle(panel.eligible, !panel.allSelected)
                        }
                        Label {
                            visible: panel.selectedKeys.length > 0
                            color: root.theme.accent
                            text: "已选 " + panel.selectedKeys.length + " 项"
                        }
                        AppButton {
                            objectName: "clearSafetySelection"
                            visible: panel.selectedKeys.length > 0
                            text: "清空选择"
                            implicitWidth: 78
                            quiet: true
                            theme: root.theme
                            onClicked: panel.selectedKeys = []
                        }
                        Item { Layout.fillWidth: true }
                        AppButton {
                            objectName: "batchBlockSongs"
                            theme: root.theme
                            enabled: panel.selectedKeys.length > 0
                            implicitWidth: 116
                            glyph: "missing"
                            text: "移除所选"
                            textColor: enabled ? "#ffad54" : foreground
                            QonicTip { message: "保留本地文件，将所选路径加入黑名单"; theme: root.theme }
                            onClicked: removal.ask("block", panel.selectedKeys)
                        }
                        AppButton {
                            objectName: "batchDeleteSongs"
                            theme: root.theme
                            destructive: true
                            enabled: panel.selectedKeys.length > 0
                            implicitWidth: 116
                            glyph: "trash"
                            text: "删除所选"
                            textColor: enabled ? "#ff6974" : foreground
                            QonicTip { message: "将所选的可用文件移到系统回收站"; theme: root.theme }
                            onClicked: removal.ask("delete", panel.selectedKeys)
                        }
                    }
                    ListView {
                        id: list
                        Layout.fillWidth: true
                        Layout.fillHeight: true
                        clip: true
                        spacing: 16
                        enabled: !!root.library && !root.library.isScanning
                        model: panel.section ? panel.section.entries : []
                        ScrollBar.vertical: QonicScrollBar { theme: root.theme }
                        delegate: SafetyRecord {
                            required property var modelData
                            width: list.width - 18
                            entry: modelData
                            selectedSet: panel.selectedSet
                            onMark: key => panel.toggle([key], !panel.selectedSet.has(key))
                            section: panel.section || ({icon:"",label:""})
                            tint: panel.shade(entry.category)
                            theme: root.theme
                            onAction: function(kind, record) {
                                const file = record.sources[record.sources.length-1]
                                if (kind === "keep" || kind === "unkeep") {
                                    root.library.safetyAction(kind, record.key, "")
                                    return
                                }
                                if (kind === "merge") {
                                    merge.ask(record)
                                    return
                                }
                                if (kind === "block") {
                                    removal.ask("block", [record.key])
                                    return
                                }
                                if (kind === "locate") {
                                    picker.identity = record.key
                                    picker.open()
                                    return
                                }
                                if (kind === "accept") {
                                    confirm.ask("locate", {key:record.key,other:file.url},
                                        "确认仍是同一版本？当前文件将继承原歌单、收藏和历史。\n" + file.path)
                                    return
                                }
                                const prompts = {
                                    independent:"保持两首歌曲独立？内容不变时不再提示。",
                                    split:"解除整组归并？各音源将独立显示和播放。",
                                    default:"下次加载此组歌曲时优先使用这个文件？",
                                }
                                confirm.ask(kind, record, prompts[kind] + "\n" + file.path)
                            }
                        }
                    }
                }
            }
            Label {
                visible: !panel.showingCopies && !panel.section
                Layout.fillWidth: true
                Layout.fillHeight: true
                horizontalAlignment: Text.AlignHCenter
                verticalAlignment: Text.AlignVCenter
                text: root.library && root.library.isScanning ? "正在核对歌曲…" : "当前没有待处理记录"
                color: root.theme.secondaryText
            }
        }
        SongRemoval { id: removal; library: root.library; theme: root.theme }
        MergeSources { id: merge; library: root.library; theme: root.theme }
        FileDialog {
            id: picker
            property string identity
            onAccepted: confirm.ask("locate", {key: identity, other: selectedFile.toString()},
                "确认这是同一版本？新文件将继承原有歌单、收藏和历史。\n" + selectedFile)
        }
        ConfirmRemoval {
            id: confirm
            theme: root.theme
            onConfirmed: function(kind, key) { root.library.safetyAction(kind, key.key, key.other) }
        }
    }
}
