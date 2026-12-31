import QtQuick
import QtQuick.Layouts

PlaylistHeader {
    id: root
    readonly property var sourceAccount: typeof externalCatalog !== "undefined" && externalCatalog && externalCatalog.musicSources ? externalCatalog.musicSources.platform : null
    required property var account
    readonly property var info: account.state
    readonly property bool canUseSongs: info.canUseSongs
    backButton.objectName: "accountBack"
    coverTile.objectName: "accountPlaylistCover"
    titleLabel.objectName: "accountCollectionTitle"
    countLabel.objectName: "accountSongCount"
    backLabel: info.hasShelfParent ? "返回歌单列表" : "返回公开目录"
    coverPaths: [account.playlistImages.cover || ""]
    title: info.title
    detailsText: [info.creator, info.created ? info.created + " 创建" : "",
                  (info.description || "").trim()].filter(Boolean).join("\n")
    countText: info.batch ? "已选 " + info.checkedCount + " 首" : info.size + " 首"
    selectionActive: info.batch
    onVisibleChanged: if (!visible) actions.close()

    RowLayout {
        spacing: root.theme.spaceMd
        visible: !root.info.batch
        PlaylistPlayButton {
            objectName: "accountPlayAll"
            theme: root.theme
            enabled: root.canUseSongs
            onClicked: root.account.playCollection(false)
            QonicTip {
                theme: root.theme
                message: "按歌单顺序播放，每首歌在播放时核对权限。"
            }
        }
        SourceSubscribe {
            objectName: "nePlaylistSubscribe"
            theme: root.theme
            iconOnly: root.width < 790
            playlistKey: root.info.subscriptionKey || ""
        }
        AppButton {
            objectName: "accountRefresh"
            theme: root.theme
            glyph: root.info.busy ? "close" : "refresh"
            enabled: root.info.canRead || root.info.busy
            text: root.info.checkingIdentity ? "核验中" : root.info.busy ? "取消" : "刷新"
            onClicked: root.info.busy ? root.account.cancel() : root.account.refresh()
        }
        AppButton {
            id: more
            objectName: "accountPlaylistMore"
            theme: root.theme
            glyph: "more"
            iconOnly: true
            implicitWidth: implicitHeight
            Accessible.name: "更多歌单操作"
            enabled: root.canUseSongs || !!librarySync.visible
            onClicked: actions.popupAtAnchor(more)
            QonicMenu {
                id: actions
                theme: root.theme
                alignToLeftEdge: true
                QonicMenuItem {
                    id: librarySync
                    objectName: "neSyncAll"
                    visible: !!sourceAccount && !!sourceAccount.edits
                             && sourceAccount.edits.signed
                    text: "刷新全部个人歌单"
                    theme: root.theme
                    glyph: "refresh"
                    onTriggered: sourceAccount.account.syncLibrary()
                }
                QonicMenuItem {
                    objectName: "accountBatch"
                    enabled: root.canUseSongs
                    text: "批量操作"
                    glyph: "batch"
                    theme: root.theme
                    onTriggered: root.account.setBatch(true)
                }
                QonicMenuItem {
                    objectName: "accountAppendAll"
                    enabled: root.canUseSongs
                    text: "全部加入播放队列"
                    glyph: "queueAdd"
                    theme: root.theme
                    onTriggered: root.account.playCollection(true)
                }
                QonicMenuSeparator {
                    theme: root.theme
                    visible: preload.visible
                }
                QonicMenuItem {
                    id: preload
                    objectName: "accountLoadAll"
                    enabled: root.canUseSongs
                    visible: !root.info.loaded && root.info.size > root.info.pageSize
                    text: root.info.partial ? "载入已返回项" : "仅载入整单"
                    glyph: "list"
                    theme: root.theme
                    onTriggered: root.info.partial ? root.account.loadReturned() : root.account.loadAll()
                }
            }
        }
    }
    RowLayout {
        visible: root.info.batch
        spacing: root.theme.spaceSm
        AppButton {
            objectName: "accountTogglePage"
            theme: root.theme
            enabled: root.info.canTogglePage
            text: root.info.pageChecked ? "取消本页" : "全选本页"
            onClicked: root.account.togglePage()
        }
        AppButton {
            objectName: "accountPlayBatch"
            theme: root.theme
            enabled: root.info.canSubmitBatch
            text: "播放选中"
            glyph: "play"
            implicitWidth: 104
            onClicked: root.account.submitBatch(false)
        }
        AppButton {
            objectName: "accountAppendBatch"
            theme: root.theme
            enabled: root.info.canSubmitBatch
            text: "加入队列"
            glyph: "queueAdd"
            implicitWidth: 104
            onClicked: root.account.submitBatch(true)
        }
        AppButton {
            objectName: "accountEndBatch"
            theme: root.theme
            text: "取消"
            implicitWidth: 64
            onClicked: root.account.setBatch(false)
        }
    }
}
