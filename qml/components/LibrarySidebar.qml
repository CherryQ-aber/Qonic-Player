import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

Rectangle {
    id: root
    required property var theme
    required property var presentationState
    required property var libraryViewModel
    property var catalog: null
    property bool external: false

    property var guardLeave: action => action()
    signal sectionRequested(string section)
    signal addAudioRequested()
    signal addFolderRequested()
    readonly property string selectedLocation:
        root.presentationState.navigationLocation

    radius: theme.largeSurfaceRadius
    color: theme.interfaceStyle.fade(theme.sidebar)
    clip: true
    SoftGlassSurface {
        objectName: "librarySidebarMaterial"
        style: root.theme.interfaceStyle
        layerSpec: style.rail
    }

    readonly property var navigationItems: [
        { key: "player", label: "歌曲" },
        { key: "albums", label: "专辑" },
        { key: "artists", label: "艺术家" },
        { key: "playlists", label: "歌单列表" },
        { key: "folders", label: "文件夹" },
        { key: "favorites", label: "我喜欢的音乐" },
        { key: "recent", label: "最近播放" }
    ]

    property bool personal: false
    signal personalRequested(string section, int row)
    readonly property var account: external && catalog && catalog.enabled ? catalog.account || null : null
    readonly property var info: account ? account.state : ({})
    component SideEntry: Button {
        id: entry
        required property bool selected
        required property string symbol
        property bool showSymbol: true
        Layout.fillWidth: true
        implicitHeight: root.height < 560 && (root.external || root.libraryViewModel.isScanning)
                        ? 31 : root.theme.libraryNavigationHeight
        horizontalPadding: root.width < 184 ? 4 : 6
        flat: true
        hoverEnabled: true
        Accessible.name: "打开" + text
        Accessible.selected: selected
        contentItem: Text {
            text: entry.text
            textFormat: Text.PlainText
            color: entry.selected ? root.theme.primaryText : root.theme.secondaryText
            font.pixelSize: root.theme.typeBody
            font.weight: entry.selected ? Font.DemiBold : Font.Normal
            verticalAlignment: Text.AlignVCenter
            leftPadding: 42
            elide: Text.ElideRight
            Glyph {
                visible: entry.showSymbol
                anchors.left: parent.left
                anchors.leftMargin: 15
                anchors.verticalCenter: parent.verticalCenter
                kind: entry.symbol
                ink: entry.selected ? root.theme.accent : root.theme.secondaryText
            }
        }
        background: Rectangle {
            objectName: entry.objectName + "-fill"
            radius: root.theme.rowRadius
            readonly property color classicFill: entry.selected ? root.theme.librarySelection : entry.pressed ? "#253334"
                   : entry.hovered ? "#0effffff" : "transparent"
            color: root.theme.interfaceStyle.choose(classicFill, root.theme.interaction(
                entry.hovered, entry.pressed, entry.selected, false, true))
            border.width: entry.visualFocus ? 1 : 0
            border.color: root.theme.accent
            Rectangle {
                anchors.left: parent.left
                anchors.leftMargin: root.theme.spaceXs
                anchors.verticalCenter: parent.verticalCenter
                width: 3
                height: 18
                radius: 2
                visible: entry.selected
                color: root.theme.accent
            }
        }
    }

    component Navigation: ColumnLayout {
        id: navigation
        readonly property real hiddenHeight: root.account && parent ? Math.max(0, -parent.y) : 0
        spacing: root.theme.spaceXs

        Label {
            text: root.external ? "公开目录" : "音乐库"
            color: root.theme.secondaryText
            font.pixelSize: root.theme.typeMetadata
            font.weight: Font.DemiBold
            Layout.leftMargin: root.theme.spaceSm
            Layout.bottomMargin: root.theme.spaceMd
        }

        Repeater {
            model: root.external ? (root.catalog && root.catalog.enabled ? root.catalog.navigation : []) : root.navigationItems

            delegate: SideEntry {
                required property var modelData
                objectName: (root.external ? "providerSection-" : "libraryNavigation-") + modelData.key
                selected: (root.external ? (!root.personal && root.catalog && (root.catalog.features.mixed
                                        ? root.catalog.state.portal : root.catalog.section) === modelData.key)
                                        : root.presentationState.navigationLocation === modelData.key)
                text: modelData.label
                symbol: modelData.icon || modelData.key
                // Software Shape rendering may escape the sidebar clip.
                showSymbol: GraphicsInfo.api !== GraphicsInfo.Software
                            || y + height / 2 >= navigation.hiddenHeight + 10
                onClicked: {
                    const key = modelData.key
                    if (root.external) {
                        root.sectionRequested(key)
                        root.catalog.navigate(key)
                        return
                    }
                    if (key === root.selectedLocation && key === "playlists") return
                    root.guardLeave(() => {
                        root.libraryViewModel.clearGroupFilter()
                        root.presentationState.setNavigationLocation(key)
                    })
                }
            }
        }

        Rectangle {
            visible: !!root.account
            Layout.fillWidth: true
            Layout.preferredHeight: 1
            Layout.margins: 5
            color: root.theme.separator
        }
        Label {
            visible: !!root.account
            text: root.info.signed && root.info.checkingIdentity ? "正在核验账号…" : "我的音乐"
            color: root.theme.secondaryText
            font.pixelSize: root.theme.typeMetadata
            font.weight: Font.DemiBold
            Layout.leftMargin: root.theme.spaceSm
            Layout.bottomMargin: 3
        }
    }

    ColumnLayout {
        anchors.fill: parent
        anchors.margins: root.theme.spaceMd
        spacing: root.theme.spaceXs

        Loader {
            Layout.fillWidth: true
            visible: active
            active: !root.account
            sourceComponent: Navigation {}
        }
        ShelfNavigator {
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.minimumHeight: 0
            visible: !!root.account
            navigation: Navigation {}
            theme: root.theme
            account: root.account
            personal: root.personal
            onOpened: (section, row, play) => root.personalRequested(section, row)
        }
        Item { Layout.fillHeight: true; visible: !root.account }

        Rectangle {
            visible: !root.external
            Layout.fillWidth: true
            Layout.preferredHeight: 1
            color: root.theme.separator
        }

        AppButton {
            visible: !root.external
            Layout.fillWidth: true
            implicitHeight: root.theme.librarySidebarActionHeight
            text: "添加音频"
            quiet: true
            theme: root.theme
            onClicked: root.addAudioRequested()
        }
        AppButton {
            visible: !root.external
            Layout.fillWidth: true
            implicitHeight: root.theme.librarySidebarActionHeight
            text: "添加音乐文件夹"
            quiet: true
            theme: root.theme
            onClicked: root.addFolderRequested()
        }
        AppButton {
            visible: !root.external
            Layout.fillWidth: true
            implicitHeight: root.theme.librarySidebarActionHeight
            text: root.libraryViewModel.removingSongs ? "正在处理…" : root.libraryViewModel.isScanning ? "正在扫描…" : "重新扫描音乐库"
            quiet: true
            enabled: !root.libraryViewModel.isScanning
            theme: root.theme
            onClicked: root.libraryViewModel.rescan()
        }
        AppButton {
            Layout.fillWidth: true
            implicitHeight: root.theme.librarySidebarActionHeight
            visible: !root.external && root.libraryViewModel.isScanning && !root.libraryViewModel.removingSongs
            text: "取消扫描"
            quiet: true
            theme: root.theme
            onClicked: root.libraryViewModel.cancelScan()
        }
        Label {
            Layout.fillWidth: true
            visible: !root.external && root.libraryViewModel.isScanning
            text: root.libraryViewModel.scanStatus
            color: root.theme.mutedText
            font.pixelSize: root.theme.typeCaption
            wrapMode: Text.Wrap
        }
        Label {
            Layout.fillWidth: true
            visible: !root.external && root.height >= 560 && !root.libraryViewModel.isScanning
            text: "也可以从资源管理器拖入音频"
            color: root.theme.mutedText
            font.pixelSize: root.theme.typeCaption
            wrapMode: Text.Wrap
            horizontalAlignment: Text.AlignHCenter
        }
    }
}
