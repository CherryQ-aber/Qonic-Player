import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Popup {
    id: dialog
    required property var theme
    required property var library
    objectName: "folderPlaylistDialog"
    parent: Overlay.overlay
    anchors.centerIn: parent
    width: Math.min(870, parent ? parent.width - 40 : 870)
    height: Math.min(singlePath ? (error || list.contentHeight > 96 ? 394 : 326) : 624, parent ? parent.height - 36 : 624)
    modal: true
    focus: true
    padding: 22
    closePolicy: writing ? Popup.NoAutoClose : Popup.CloseOnEscape
    Overlay.modal: Rectangle { color: "#96060a11" }
    background: PopupSurface {
        radius: dialog.theme.largeSurfaceRadius
        paletteTheme: dialog.theme
    }

    property string singlePath: ""
    property var folders: []
    property var picks: ({})
    property var edits: ({})
    property var targets: ({})
    property bool loading: false
    property bool writing: false
    property string error: ""
    readonly property string policy: ["skip", "append", "separate"][conflict.currentIndex] || "skip"
    readonly property var filtered: {
        const query = search.text.trim().toLowerCase()
        if (singlePath) return folders.filter(f => f.path === singlePath)
        return query ? folders.filter(f => f.path.toLowerCase().includes(query)) : folders
    }
    readonly property var requests: folders.filter(f => picks[f.path]).map(f => ({
        path: f.path, name: nameFor(f), targetId: targets[f.path] || 0
    }))
    readonly property var review: {
        const rows = requests.length && !loading && !writing
            ? library.previewFolderPlaylists(requests, policy, recursive.checked) : []
        const byPath = {}
        let errors = 0
        for (const row of rows) {
            byPath[row.path] = row
            if (row.action === "error") errors++
        }
        return {plans: byPath, errors: errors, ready: rows.length === requests.length}
    }
    function nameFor(folder) {
        return edits[folder.path] === undefined ? folder.name : edits[folder.path]
    }
    function put(map, path, value) {
        const copy = Object.assign({}, map)
        copy[path] = value
        return copy
    }
    function start(path) {
        singlePath = path
        folders = []
        edits = ({})
        targets = ({})
        picks = path ? put({}, path, true) : ({})
        search.clear()
        recursive.checked = false
        conflict.currentIndex = 0
        open()
        reload()
    }
    function reload() {
        error = ""
        loading = true
        library.prepareFolderPlaylists()
    }
    function chooseAll(checked) {
        const next = Object.assign({}, picks)
        for (const entry of filtered) next[entry.path] = checked
        picks = next
    }
    onClosed: {
        library.cancelFolderPlaylists()
        folders = []
        picks = ({})
        edits = ({})
        targets = ({})
    }
    Connections {
        target: dialog.visible ? dialog.library : null
        function onFolderPlaylistReady(rows) {
            dialog.folders = rows
            dialog.loading = false
            if (dialog.singlePath && !dialog.filtered.length)
                dialog.error = "文件夹已变化，请返回音乐库重新选择"
        }
        function onFolderPlaylistError(message) {
            dialog.error = message
            dialog.loading = false
            dialog.writing = false
        }
        function onFolderPlaylistFinished(result) {
            dialog.writing = false
            dialog.close()
        }
    }

    contentItem: ColumnLayout {
        spacing: 12
        RowLayout {
            Glyph { kind: "playlistAdd"; ink: dialog.theme.accent }
            Label {
                Layout.fillWidth: true
                text: dialog.singlePath ? "从此文件夹创建歌单" : "批量创建歌单"
                font.pixelSize: 20
                font.weight: Font.DemiBold
                color: dialog.theme.primaryText
            }
            AppButton {
                theme: dialog.theme
                glyph: "close"
                text: "关闭"
                iconOnly: true
                quiet: true
                implicitWidth: 34
                enabled: !dialog.writing
                Accessible.name: text
                onClicked: dialog.close()
            }
        }
        Label {
            Layout.fillWidth: true
            text: "按文件所在目录整理已入库歌曲。每个目录单独生成歌单，后续变化不会自动同步。"
            color: dialog.theme.secondaryText
            wrapMode: Text.Wrap
        }
        RowLayout {
            Layout.fillWidth: true
            enabled: !dialog.writing
            PreferenceSwitch {
                id: recursive
                objectName: "folderPlaylistRecursive"
                Layout.maximumWidth: 176
                theme: dialog.theme
                text: "包含子文件夹"
            }
            Item { Layout.fillWidth: true }
            Label { text: "同名歌单"; color: dialog.theme.secondaryText }
            ChoiceField {
                id: conflict
                objectName: "folderPlaylistConflict"
                theme: dialog.theme
                Layout.preferredWidth: 210
                model: ["跳过已有歌单", "向已有歌单追加新歌", "创建独立歌单并自动编号"]
            }
        }
        RowLayout {
            visible: !dialog.singlePath
            enabled: !dialog.loading && !dialog.writing
            LibrarySearchField {
                id: search
                objectName: "folderPlaylistSearch"
                Layout.fillWidth: true
                theme: dialog.theme
                placeholderText: "按文件夹名称或路径筛选"
            }
            AppButton {
                objectName: "folderPlaylistAll"
                text: search.text.trim() ? "全选结果" : "全选"
                theme: dialog.theme
                quiet: true
                onClicked: dialog.chooseAll(true)
            }
            AppButton {
                objectName: "folderPlaylistNone"
                text: search.text.trim() ? "取消选中结果" : "取消全选"
                implicitWidth: 108
                theme: dialog.theme
                quiet: true
                onClicked: dialog.chooseAll(false)
            }
        }
        QonicListView {
            id: list
            objectName: "folderPlaylistList"
            Layout.fillWidth: true
            Layout.fillHeight: true
            theme: dialog.theme
            enabled: !dialog.loading && !dialog.writing
            model: dialog.filtered
            ScrollBar.vertical.visible: contentHeight > height
            spacing: 5
            Label {
                anchors.centerIn: parent
                visible: dialog.loading || !list.count
                text: dialog.loading ? "正在核对已入库的文件…" : search.text ? "没有匹配的文件夹" : "暂无已索引的文件夹"
                color: dialog.theme.secondaryText
            }
            delegate: Rectangle {
                id: row
                required property var modelData
                readonly property string path: modelData.path
                readonly property bool chosen: !!dialog.picks[path]
                readonly property var scope: recursive.checked ? modelData.tree : modelData.direct
                readonly property var plan: dialog.review.plans[path] || null
                readonly property bool needsTarget: !!plan && plan.choices.length > 0
                width: list.safeContentWidth
                height: needsTarget ? 128 : 84
                radius: dialog.theme.rowRadius
                color: chosen ? dialog.theme.selected : dialog.theme.well
                RowLayout {
                    anchors.fill: parent
                    anchors.margins: 10
                    spacing: 12
                    AppButton {
                        objectName: "folderPlaylistPick"
                        visible: !dialog.singlePath
                        theme: dialog.theme
                        Layout.preferredWidth: 36
                        glyph: row.chosen ? "check" : "folders"
                        selected: row.chosen
                        text: row.chosen ? "取消选择" : "选择"
                        iconOnly: true
                        Accessible.name: text + row.path
                        Accessible.checkable: true
                        Accessible.checked: row.chosen
                        QonicTip { theme: dialog.theme; message: parent.text + "此文件夹" }
                        onClicked: dialog.picks = dialog.put(dialog.picks, row.path, !row.chosen)
                    }
                    ColumnLayout {
                        Layout.fillWidth: true
                        Layout.minimumWidth: 0
                        spacing: 2
                        Label {
                            Layout.fillWidth: true
                            font.weight: Font.DemiBold
                            text: row.modelData.name
                            textFormat: Text.PlainText
                            color: dialog.theme.primaryText
                            elide: Text.ElideMiddle
                        }
                        Label {
                            Layout.fillWidth: true
                            text: row.path
                            textFormat: Text.PlainText
                            elide: Text.ElideMiddle
                            font.pixelSize: dialog.theme.typeCaption
                            color: dialog.theme.secondaryText
                            HoverHandler { id: pathHover }
                            QonicTip { theme: dialog.theme; requested: pathHover.hovered; message: row.path }
                        }
                        Label {
                            Layout.fillWidth: true
                            font.pixelSize: dialog.theme.typeCaption
                            text: (row.scope.count ? row.scope.count + " 首可用" : "无可用歌曲，将跳过")
                                    + (row.scope.notes ? " · " + row.scope.notes : "")
                            color: row.scope.count ? dialog.theme.accent : dialog.theme.secondaryText
                            elide: Text.ElideRight
                            HoverHandler { id: countHover }
                            QonicTip { theme: dialog.theme; requested: countHover.hovered && parent.truncated; message: parent.text }
                        }
                    }
                    ColumnLayout {
                        Layout.preferredWidth: row.width * 0.4
                        Layout.minimumWidth: 0
                        spacing: 4
                        LibrarySearchField {
                            objectName: "folderPlaylistName"
                            theme: dialog.theme
                            Layout.fillWidth: true
                            enabled: row.chosen
                            showSearchIcon: false
                            placeholderText: "歌单名称"
                            Accessible.name: "歌单名称"
                            text: dialog.nameFor(row.modelData)
                            onTextEdited: {
                                dialog.targets = dialog.put(dialog.targets, row.path, 0)
                                dialog.edits = dialog.put(dialog.edits, row.path, text)
                            }
                        }
                        ChoiceField {
                            visible: row.needsTarget
                            theme: dialog.theme
                            Layout.fillWidth: true
                            model: row.needsTarget ? row.plan.choices.map(o => o.label) : []
                            currentIndex: row.needsTarget ? row.plan.choices.findIndex(o => o.key === row.plan.target) : -1
                            displayText: currentIndex < 0 ? "选择要追加的歌单" : currentText
                            onActivated: i => dialog.targets = dialog.put(dialog.targets, row.path, row.plan.choices[i].key)
                        }
                        Label {
                            Layout.fillWidth: true
                            text: row.plan ? row.plan.hint : ""
                            textFormat: Text.PlainText
                            font.pixelSize: dialog.theme.typeCaption
                            color: row.plan && row.plan.action === "error" ? dialog.theme.error : dialog.theme.secondaryText
                            elide: Text.ElideRight
                            HoverHandler { id: hintHover }
                            QonicTip { theme: dialog.theme; requested: hintHover.hovered && parent.truncated; message: parent.text }
                        }
                    }
                }
            }
        }
        RowLayout {
            visible: !!dialog.error
            Label {
                Layout.fillWidth: true
                text: dialog.error
                color: dialog.theme.error
                wrapMode: Text.Wrap
            }
            AppButton { theme: dialog.theme; text: "刷新"; onClicked: dialog.reload() }
        }
        RowLayout {
            Label {
                Layout.fillWidth: true
                color: dialog.review.errors ? dialog.theme.error : dialog.theme.secondaryText
                text: dialog.writing ? "正在保存歌单…" : "已选 " + dialog.requests.length + " 个文件夹"
                      + (dialog.review.errors ? " · 请检查 " + dialog.review.errors + " 项名称或目标" : "")
            }
            AppButton {
                theme: dialog.theme
                text: "取消"
                quiet: true
                enabled: !dialog.writing
                onClicked: dialog.close()
            }
            AppButton {
                objectName: "folderPlaylistConfirm"
                theme: dialog.theme
                glyph: "playlistAdd"
                text: dialog.policy === "append" ? "确认创建或追加" : "确认创建"
                Layout.preferredWidth: 150
                selected: true
                enabled: !dialog.loading && !dialog.writing && !dialog.error && dialog.requests.length > 0
                         && dialog.review.ready && dialog.review.errors === 0
                onClicked: dialog.writing = dialog.library.createFolderPlaylists(
                    dialog.requests, recursive.checked, dialog.policy)
            }
        }
    }
}
