import QtQuick
import QtQuick.Controls
import QtQuick.Layouts
import "components"
import "components/EchoStyle.js" as EchoStyle
import "pages"
import "theme"

ApplicationWindow {
    id: window
    readonly property bool echo: appSettingsViewModel.visualPreset === "echo"
    readonly property bool rave: appSettingsViewModel.visualPreset === "rave"
    readonly property bool separateCore: echo || rave
    readonly property string compositionKey: rave
        ? (appSettingsViewModel.raveLyricsVisible ? "lyrics" : "center")
        : echo
        ? (appSettingsViewModel.echoLyricsVisible ? "panorama" : "center")
        : appSettingsViewModel.environment.composition
    readonly property bool showingLyrics: ["lyrics","panorama"].includes(compositionKey)
    function toggleLyricStage() {
        sceneHost.leaveScene()
        if (appPresentationViewModel.activeContext === "lyrics"
                || appPresentationViewModel.workspaceContext === "lyrics")
            appPresentationViewModel.togglePlaybackContext("lyrics")
        appSettingsViewModel.toggleLyricStage()
    }
    font.family: "Microsoft YaHei UI"
    flags: Qt.Window | Qt.FramelessWindowHint | Qt.WindowMinimizeButtonHint
    width: playerViewModel.windowWidth
    height: playerViewModel.windowHeight
    minimumWidth: desktopViewModel.miniPlayer ? desktopViewModel.miniWindowWidth : 1100
    minimumHeight: desktopViewModel.miniPlayer ? desktopViewModel.miniWindowHeight : 700
    // Restore geometry before the native frame is first shown. Product-level
    // content always starts at Immersive Home; Floating Player stays session-only.
    visible: false
    title: Qt.platform.os === "windows" && playerViewModel.hasTrack
           ? playerViewModel.trackTitle + " - " + playerViewModel.artist + " · Qonic Player"
           : "Qonic Player"
    readonly property bool maximized: visibility === Window.Maximized
    // The native DWM policy owns the actual full-window rounding. This QML
    // state exposes the normal/maximized contract without inventing a second
    // surface or changing Floating Player geometry.
    readonly property bool roundedFullWindowSurface: !desktopViewModel.miniPlayer
                                                     && !maximized && !desktopViewModel.fullscreen
    // On Windows the compositor can display the bare surface before Qt's
    // first swap. Only the initial entrance needs this gate, never a restore.
    property bool firstFramePending: false
    opacity: firstFramePending ? 0 : 1
    color: theme.background
    // Native Qt Quick delegates (including checkbox indicators) inherit these
    // roles too. A system highlight must not introduce another row colour.
    palette.window: theme.background
    palette.windowText: theme.primaryText
    palette.text: theme.primaryText
    palette.button: theme.input
    palette.buttonText: theme.primaryText
    palette.base: theme.input
    palette.mid: theme.border
    palette.highlight: theme.accentFill
    palette.highlightedText: theme.accentInk
    palette.placeholderText: theme.mutedText
    Connections {
        target: window.firstFramePending ? window : null
        function onFrameSwapped() { window.firstFramePending = false }
    }
    Timer {
        running: window.firstFramePending
        interval: 1500
        onTriggered: window.firstFramePending = false
    }
    readonly property var appPlayerViewModel: playerViewModel
    readonly property var appPresentationViewModel: presentationViewModel
    readonly property var appLibraryViewModel: libraryViewModel
    readonly property var appEcosystemViewModel: ecosystemViewModel
    readonly property var appDesktopViewModel: desktopViewModel
    readonly property var appSettingsViewModel: settingsViewModel
    readonly property var appVisualAnalysisViewModel: visualAnalysisViewModel
    readonly property var appRhythmAnalysisViewModel: rhythmAnalysisViewModel
    readonly property var shellTheme: theme
    readonly property var drawerTheme: theme.interfaceStyle.active && theme.interfaceStyle.pale
                                      ? lightDrawer : theme
    readonly property var sceneHost: appPresentationViewModel.extensions
    // Report only actually mounted visuals to an active, opted-in observer.
    readonly property string presentedVisual: {
        if (!sceneHost.observing || startup.active || !ambientField.visible
                || !visible || visibility === Window.Minimized) return ""
        const prefs = appSettingsViewModel
        if (echo) return echoScene.core && echoScene.core.backgroundReady ? "echo." + prefs.echo.echoStyle : ""
        if (rave) return raveScene.core && theme.raveAvailable ? "rave." + prefs.rave.raveScene : ""
        const background = space.running ? "ambient." + prefs.environment.kind : "ambient.static"
        return "core." + prefs.visualPreset + "|" + background
    }
    onPresentedVisualChanged: sceneHost.visualPresented(presentedVisual)
    readonly property bool borrowed: sceneHost.sceneActive
    readonly property bool integrated: borrowed && !appDesktopViewModel.miniPlayer && sceneHost.sceneIntegrated

    // Keep both kinds of navigation in the original title row. Music tools
    // borrow it on demand and use the original widgets, shortcuts and popups.
    property bool musicTools: false
    readonly property bool showingSceneTools: integrated && !musicTools
    readonly property bool allowSceneMotion: visible && active && visibility !== Window.Minimized
        && !appDesktopViewModel.miniPlayer && !appPresentationViewModel.reducedMotion
    onIntegratedChanged: if (!integrated) musicTools = false
    function presentMusicTools(show) {
        if (!integrated) return
        musicTools = show
        if (show) {
            globalSearch.forceActiveFocus(Qt.ShortcutFocusReason)
            globalSearch.selectAll()
        } else {
            if (scopeMenu.visible) scopeMenu.close()
            if (searchResults.visible) searchResults.dismiss()
            sceneSlot.forceActiveFocus(Qt.OtherFocusReason)
        }
    }

    component HeaderIcon: AppButton {
        required property string hint
        inkPalette: window.shellTheme.interfaceStyle.headerInk
        theme: window.shellTheme
        quiet: true
        iconOnly: true
        Layout.preferredWidth: window.integrated ? 34 : 40
        Layout.minimumWidth: Layout.preferredWidth
        Layout.maximumWidth: Layout.preferredWidth
        Accessible.name: text
        Accessible.description: hint
        QonicTip { message: parent.hint; theme: window.shellTheme; requested: parent.enabled && (parent.hovered || parent.visualFocus) }
    }

    function leavePlaylist(action) {
        if (!libraryPage.visible || !libraryPage.playlistDetail || !appLibraryViewModel.playlistOrderDirty) {
            action()
            return
        }
        orderExit.nextAction = action
        orderExit.playlistId = appLibraryViewModel.activePlaylistId
        orderExit.failure = ""
        orderExit.open()
    }

    function changeSurface(target, action) {
        sceneHost.leaveScene()
        const nav = appPresentationViewModel
        // Expanding the same playlist from the compact panel keeps its draft.
        if (target !== nav.currentSurface && (target === "playlist"
                || (target === "library" && nav.navigationLocation === "playlists")))
            action()
        else
            leavePlaylist(action)
    }

    function dismissTopPanel() {
        const side = panelDismiss.topPanel
        if (!side) return
        const close = () => {
            if (panelDismiss.topPanel !== side) return
            appPresentationViewModel.back()
            contentHost.forceActiveFocus(Qt.OtherFocusReason)
        }
        if (side === "left") leavePlaylist(close)
        else close()
    }

    function goBack() {
        if (borrowed || sceneHost.scenePending) {
            sceneHost.escapeScene()
            return
        }
        const nav = appPresentationViewModel
        if (!nav.workspaceContext && libraryPage.backOnline()) return
        if (nav.workspaceContext || (nav.currentSurface === "home"
                && nav.activeContext && nav.preferredSide === "right"))
            nav.back()
        else
            leavePlaylist(() => nav.back())
    }

    function browse(location) {
        sceneHost.leaveScene()
        if (appPresentationViewModel.currentSurface !== "home")
            return
        leavePlaylist(() => {
            if (!(appPresentationViewModel.leftPanel && appPresentationViewModel.navigationLocation === location))
                appLibraryViewModel.clearGroupFilter()
            appPresentationViewModel.toggleLeft(location)
        })
    }

    function openAppearance(spatial) {
        sceneHost.leaveScene()
        settingsPage.navigate(spatial ? 5 : 2)
        leavePlaylist(() => appPresentationViewModel.openSurface("settings"))
    }

    function toggleMaximized() {
        if (desktopViewModel.miniPlayer)
            desktopViewModel.toggleMiniPlayer(window)
        else if (desktopViewModel.fullscreen)
            desktopViewModel.toggleFullscreen(window)
        else if (window.maximized)
            window.showNormal()
        else
            window.showMaximized()
    }

    // Only the controls in the two side panels need a light background palette.
    // The scene, lyrics on the stage and full library keep their original theme.
    Theme {
        id: lightDrawer
        lightPanel: true
        interfaceStyle: window.shellTheme.interfaceStyle
        environment: window.shellTheme.environment
        // The appearance controls also describe the renderer backing this scene.
        environmentAvailable: window.shellTheme.environmentAvailable
        echoAvailable: window.shellTheme.echoAvailable
        echoBeachAvailable: window.shellTheme.echoBeachAvailable
        echoWorldAvailable: window.shellTheme.echoWorldAvailable
        echoDeepAvailable: window.shellTheme.echoDeepAvailable
        echoStudyAvailable: window.shellTheme.echoStudyAvailable
        nexusAvailable: window.shellTheme.nexusAvailable
        aetherAvailable: window.shellTheme.aetherAvailable
        raveAvailable: window.shellTheme.raveAvailable
        requestedMaterial: window.shellTheme.requestedMaterial
        frostSupported: window.shellTheme.frostAvailable
        reduced: window.shellTheme.reduced
        accentFill: window.shellTheme.accentFill
    }

    Theme {
        id: theme
        libraryMode: !desktopViewModel.miniPlayer
            && ["library", "playlist", "album", "artist", "queue"].includes(presentationViewModel.currentSurface)
        interfaceAppearance: window.appSettingsViewModel.interfaceAppearance
        barTint: window.appSettingsViewModel.barTint
        accentFill: window.appSettingsViewModel.accentColor
        // Use the scene's stable pigments rather than measuring animated frames.
        sceneIntegrated: window.integrated
        readonly property var pressing: window.echo ? EchoStyle.get(window.appSettingsViewModel.echo.echoStyle) : null
        tintFollowsArtwork: !interfaceStyle.onStage || (!window.separateCore && space.artworkDriven)
        backdropLuminance: {
            if (!interfaceStyle.onStage) return window.appLibraryViewModel.artworkLuminance
            if (pressing) return interfaceStyle.luminance(pressing.paper)
            if (window.rave) return 0
            return space.backdropLuminance
        }
        // Sleeve-derived fields stay dark after grading, even for a light cover.
        paleBars: !!pressing && interfaceStyle.brightBackdrop
        paleRecord: !!pressing && interfaceStyle.luminance(pressing.vinyl) > .22
        libraryShadersReady: filamentBackend && typeof qonicLibraryGlassReady !== "undefined" && qonicLibraryGlassReady
        requestedMaterial: window.appSettingsViewModel.material
        environment: window.integrated ? sceneField : ambientField
        environmentAvailable: space.supported
        readonly property bool filamentBackend: [GraphicsInfo.Direct3D11, GraphicsInfo.Direct3D12,
            GraphicsInfo.OpenGL, GraphicsInfo.Vulkan, GraphicsInfo.Metal].includes(ambientField.GraphicsInfo.api)
        nexusAvailable: filamentBackend && typeof qonicNexusReady !== "undefined" && qonicNexusReady && !nexusFailed
        aetherAvailable: filamentBackend && typeof qonicAetherReady !== "undefined" && qonicAetherReady && !aetherFailed
        raveOnStage: window.rave && ambientField.mounted
        raveAvailable: filamentBackend && typeof qonicRaveReady !== "undefined" && qonicRaveReady && !raveFailed
        echoAvailable: filamentBackend && typeof qonicEchoReady !== "undefined" && qonicEchoReady && !echoFailed
        echoBeachAvailable: echoAvailable && typeof qonicEchoBeachReady !== "undefined"
                            && qonicEchoBeachReady && !echoBeachFailed
        echoWorldAvailable: echoAvailable && typeof qonicEchoWorldReady !== "undefined"
                            && qonicEchoWorldReady && !echoWorldFailed
        echoDeepAvailable: echoAvailable && typeof qonicEchoDeepReady !== "undefined"
                           && qonicEchoDeepReady && !echoDeepFailed
        echoStudyAvailable: echoAvailable && typeof qonicEchoStudyReady !== "undefined"
                            && qonicEchoStudyReady && !echoStudyFailed
        // Pale petals in the upper right of the pond also sit behind window controls.
        echoInk: window.echo && ambientField.mounted
                 && ["ink", "beach", "lotus", "nap", "snow", "study"].includes(window.appSettingsViewModel.echo.echoStyle)
        frostSupported: ambientField.GraphicsInfo.api === GraphicsInfo.Direct3D11
        reduced: presentationViewModel.reducedMotion
        artworkPaletteSource: window.appLibraryViewModel
    }

    Loader {
        objectName: "libraryBackdrop"
        // The stage and borrowed scenes own their backgrounds. Floating mode
        // uses this same field even if the main player was on the home page.
        active: theme.interfaceStyle.active && (desktopViewModel.miniPlayer
                || (!window.borrowed && presentationViewModel.currentSurface !== "home"))
        anchors.fill: parent
        enabled: false
        opacity: theme.interfaceStyle.amount
        sourceComponent: SoftGlassBackdrop {
            style: theme.interfaceStyle
            paletteSource: theme.artworkPaletteSource
        }
    }

    Item {
        id: ambientField
        readonly property real illumination: window.echo ? (theme.echoInk ? 1 : .26)
                                               : window.rave ? .32 : space.dynamic ? space.options.brightness/100 : 0
        readonly property color edgeTint: raveScene.core ? "#9586ff"
                                          : echoScene.core ? echoScene.core.art.rim
                                          : space.light
        // On return to Static, release the shader immediately and fade the old
        // backdrop in without retaining a full-window transition texture.
        Connections {
            target: space
            function onDynamicChanged() {
                if (!window.separateCore && !space.dynamic && ambientField.visible && !theme.reduced)
                    restoreBackdrop.restart()
            }
        }
        NumberAnimation {
            id: restoreBackdrop
            target: ambientField
            property: "opacity"
            from: 0.45
            to: 1
            duration: 220
        }
        readonly property bool solo: !["center","panorama"].includes(window.appSettingsViewModel.environment.composition)
        anchors.fill: parent
        readonly property bool mounted: !window.borrowed && window.appPresentationViewModel.currentSurface === "home"
            && !window.appDesktopViewModel.miniPlayer && (!startup.waiting || preparation.mounted)
        // Keep the selected scene and textures alive, but stop drawing under
        // the invitation if the user leaves the player waiting for a click.
        visible: mounted && !startup.parked
        Loader {
            anchors.fill: parent
            active: !window.borrowed && !space.dynamic && !ambientField.solo && window.appSettingsViewModel.visualPreset === "osu"
                && presentationViewModel.currentSurface === "home" && !desktopViewModel.miniPlayer
            sourceComponent: OsuBackdrop {
                artwork: window.appSettingsViewModel.showCoreArtwork ? window.appLibraryViewModel.currentArtworkUrl : ""
                accent: window.appLibraryViewModel.currentArtworkAccentColor
                motion: !window.appPresentationViewModel.reducedMotion
                centerX: contentHost.x + immersiveHome.x + immersiveHome.coreCenterX
                centerY: contentHost.y + immersiveHome.y + immersiveHome.coreCenterY
                visualHost: immersiveHome.osuVisualHost
                sceneActive: immersiveHome.enabled && immersiveHome.visible
            }
        }

        ImmersiveBackdrop {
            anchors.fill: parent
            z: 0
            visible: !window.separateCore && !space.dynamic && (ambientField.solo || window.appSettingsViewModel.visualPreset !== "osu")
                     && presentationViewModel.currentSurface === "home"
                     && !desktopViewModel.miniPlayer
            theme: theme
            libraryViewModel: window.appLibraryViewModel
            presentationState: window.appPresentationViewModel
            visualAnalysisState: window.appVisualAnalysisViewModel
            sceneActive: visible && window.active
        }
        // The canvas spans the entire window, independent of the header, dock
        // and quick drawers. Hiding any of them cannot move the spindle.
        Loader {
            id: echoScene
            readonly property EchoCore core: item as EchoCore
            anchors.fill: parent
            asynchronous: preparation.warming
            active: window.echo && ambientField.mounted && window.visible && window.visibility !== Window.Minimized
            sourceComponent: EchoCore {
                theme: window.shellTheme
                barTop: stage.immersive ? window.height : stage.barTop
                home: immersiveHome
                player: window.appPlayerViewModel
                settings: window.appSettingsViewModel
                rhythm: window.appRhythmAnalysisViewModel
                reduced: window.appPresentationViewModel.reducedMotion
            }
        }
        Loader {
            id: raveScene
            readonly property RaveCore core: item as RaveCore
            anchors.fill: parent
            asynchronous: preparation.warming
            active: window.rave && ambientField.mounted && window.visible && window.visibility !== Window.Minimized
            sourceComponent: RaveCore {
                theme: window.shellTheme
                home: immersiveHome
                player: window.appPlayerViewModel
                settings: window.appSettingsViewModel
                rhythm: window.appRhythmAnalysisViewModel
                origin: Qt.point(contentHost.x + immersiveHome.x, contentHost.y + immersiveHome.y)
                reduced: window.appPresentationViewModel.reducedMotion
            }
        }
        EnvironmentLayer {
            id: space
            selected: !window.borrowed && !window.separateCore
            keepPrepared: preparation.mounted
            coreRhythm: immersiveHome.coreRhythm
            anchors.fill: parent
            options: window.appSettingsViewModel.environment
            theme: window.shellTheme
            audio: window.appVisualAnalysisViewModel
            rhythm: window.appRhythmAnalysisViewModel
            player: window.appPlayerViewModel
            reduced: window.appPresentationViewModel.reducedMotion
            exposed: !window.borrowed && window.visible && window.visibility !== Window.Minimized && (!startup.waiting || preparation.mounted)
            origin: Qt.point(contentHost.x + immersiveHome.x + immersiveHome.coreCenterX,
                             contentHost.y + immersiveHome.y + immersiveHome.coreCenterY)
        }
    }

    // The owner lends only an inert background and a clipped header region.
    // No extension item can intercept the controls above the backdrop.
    Item {
        id: sceneField
        objectName: "extensionBackdrop"
        anchors.fill: parent
        visible: window.integrated
        clip: true
        enabled: false
        readonly property real illumination: .24
        readonly property color edgeTint: "#8fbfe4"
    }

    ColumnLayout {
        z: 1
        anchors.fill: parent
        spacing: 0
        // Warm the real text, controls and materials behind an opaque opening.
        // Input remains reserved for the opening until entry.
        opacity: startup.waiting && (!preparation.paintContent || startup.parked) ? 0 : 1
        enabled: !startup.waiting

        Item {
            id: integratedHeader
            // Only the contents of the middle slot change. The brand, system
            // controls and drag targets stay put and respond immediately.
            property real toolsOpacity: 1
            readonly property bool alternate: window.showingSceneTools
            onAlternateChanged: if (window.allowSceneMotion) toolsIn.restart()
            NumberAnimation {
                id: toolsIn
                target: integratedHeader
                property: "toolsOpacity"
                from: .32; to: 1; duration: 180
                easing.type: Easing.OutCubic
            }
            visible: !desktopViewModel.miniPlayer
            enabled: stage.topShown
            opacity: preparation.paintHeader && !startup.parked ? 1 : enabled ? (startup.opening ? startup.opening.header : 1) : 0
            Behavior on opacity { enabled: !startup.active; NumberAnimation { duration: presentationViewModel.reducedMotion ? 0 : 210 } }
            Rectangle {
                objectName: "headerPlate"
                FrostLayer { paletteTheme: window.shellTheme; corner: parent.radius; bar: true }
                readonly property var coating: theme.interfaceStyle
                // Integrated scenes paint a continuous backdrop behind their own title row.
                visible: !window.integrated && integratedHeader.opacity > 0 && !desktopViewModel.miniPlayer
                         && presentationViewModel.currentSurface === "home"
                         && (coating.active || theme.echoInk || theme.raveOnStage || theme.glassMix > 0)
                opacity: coating.active || theme.echoInk || theme.raveOnStage ? 1 : theme.glassMix
                anchors.fill: parent
                anchors.leftMargin: 10
                anchors.rightMargin: 6
                anchors.topMargin: 7
                anchors.bottomMargin: 7
                radius: 21
                color: coating.fade(theme.echoInk ? (theme.glass ? "#e012201f" : "#152120")
                                    : theme.raveOnStage ? "#b5090c24" : "#280d1826")
                border.color: coating.fade("#20ffffff")
                SoftGlassSurface {
                    style: theme.interfaceStyle
                    layerSpec: style.header
                }
            }
            objectName: "integratedHeader"
            Layout.fillWidth: true
            Layout.preferredHeight: theme.titleBarHeight
            Layout.minimumHeight: Layout.preferredHeight
            Layout.maximumHeight: Layout.preferredHeight

            RowLayout {
                anchors.fill: parent
                spacing: window.integrated ? 5 : theme.headerGroupSpacing

                Item {
                    // Keep the original layout slot even at minimum width.
                    Layout.leftMargin: theme.windowMargin
                    implicitWidth: brandButton.wordmarkWidth
                    implicitHeight: brandButton.implicitHeight
                    QonicBrandButton {
                        id: brandButton
                        x: -hitPadding
                        theme: window.shellTheme
                        navigation: window.appPresentationViewModel.extensions
                        suspended: stage.suspended
                        expanded: mainMenu.expanded
                        progress: mainMenu.progress
                        readonly property real pixelRatio: Screen.devicePixelRatio
                        onPixelRatioChanged: if (mainMenu && aboutQonic) window.closeBrandPopups()
                        enabled: !startup.active && !aboutQonic.visible
                        onActivateMenu: keyboard => {
                            if (!mainMenu.visible && !window.borrowed)
                                sceneSlot.previous = window.activeFocusItem
                            if (searchResults.visible) searchResults.dismiss()
                            if (scopeMenu.visible) scopeMenu.close()
                            mainMenu.toggle(keyboard)
                        }
                    }
                }
                // The extension can use the middle of this row, never its
                // brand, media navigation, input field or system controls.
                Item {
                    id: sceneTools
                    objectName: "extensionHeader"
                    visible: window.showingSceneTools
                    opacity: integratedHeader.toolsOpacity
                    clip: true
                    Layout.leftMargin: 16
                    Layout.fillHeight: true
                    Layout.fillWidth: true
                    Layout.preferredWidth: 580
                    Layout.minimumWidth: 220
                    MouseArea {
                        anchors.fill: parent
                        acceptedButtons: Qt.LeftButton
                        onPressed: mouse => {
                            if (desktopViewModel.fullscreen || !window.startSystemMove())
                                mouse.accepted = false
                        }
                        onDoubleClicked: window.toggleMaximized()
                    }
                }
                RowLayout {
                    visible: !desktopViewModel.miniPlayer && !window.showingSceneTools
                    opacity: integratedHeader.toolsOpacity
                    Layout.leftMargin: 12
                    spacing: theme.headerGroupSpacing
                    AppButton {
                        id: libraryNav
                        inkPalette: window.shellTheme.interfaceStyle.leftInk
                        objectName: "librarySurfaceButton"
                        text: "音乐库"
                        selected: presentationViewModel.currentSurface === "library"
                                 || presentationViewModel.currentSurface === "album"
                                 || presentationViewModel.currentSurface === "artist"
                        theme: window.shellTheme
                        Accessible.name: "打开音乐库"
                        onClicked: window.changeSurface("library", () => presentationViewModel.toggleSurface("library"))
                        Layout.preferredWidth: 92
                        glyph: "library"
                        quiet: true
                        MouseArea {
                            anchors.fill: parent
                            enabled: !window.borrowed
                            acceptedButtons: Qt.RightButton
                            onPressed: appearanceMenu.previousFocus = window.activeFocusItem
                            onClicked: appearanceMenu.popupAtAnchor(libraryNav)
                        }
                        QonicMenu {
                            id: appearanceMenu
                            objectName: "interfaceAppearanceMenu"
                            theme: window.shellTheme
                            implicitWidth: 172
                            title: "软件外观"
                            property Item previousFocus: null
                            function choose(key) {
                                if (window.appSettingsViewModel.interfaceAppearance !== key)
                                    window.appSettingsViewModel.setInterfaceAppearance(key)
                                // Qt closes the popup after triggering its item.
                                // Restore a still-live editor only after that focus transfer.
                                Qt.callLater(function() {
                                    const target = appearanceMenu.previousFocus
                                    if (!appearanceMenu.visible && !window.borrowed
                                            && target && target.visible && target.enabled)
                                        target.forceActiveFocus(Qt.OtherFocusReason)
                                    appearanceMenu.previousFocus = null
                                })
                            }
                            Repeater {
                                model: window.appSettingsViewModel.interfaceAppearances
                                delegate: QonicMenuItem {
                                    required property var modelData
                                    objectName: "libraryMenu-" + modelData.key
                                    theme: window.shellTheme
                                    text: modelData.title
                                    readonly property bool current: window.appSettingsViewModel.interfaceAppearance === modelData.key
                                    glyph: current ? "check" : ""
                                    textColor: current ? theme.accent : theme.primaryText
                                    Accessible.checkable: true
                                    Accessible.checked: current
                                    onTriggered: appearanceMenu.choose(modelData.key)
                                }
                            }
                        }
                    }
                    Rectangle {
                        implicitWidth: 1
                        implicitHeight: 19
                        color: theme.interfaceStyle.leftInk.border
                    }
                    RowLayout {
                        spacing: 3
                        Layout.preferredWidth: window.width < 1260 ? 110 : 206
                        Layout.maximumWidth: 206
                        AppButton {
                            objectName: "quickPlaylistButton"
                            inkPalette: window.shellTheme.interfaceStyle.leftInk
                            theme: window.shellTheme
                            text: "快捷歌单"
                            visible: presentationViewModel.currentSurface === "home"
                            selected: presentationViewModel.leftPanel && presentationViewModel.navigationLocation === "playlists"
                            Accessible.name: text
                            onClicked: window.browse("playlists")
                            QonicTip { message: parent.text; theme: window.shellTheme; requested: parent.hovered && parent.iconOnly && !parent.selected }
                            iconOnly: window.width < 1260
                            Layout.preferredWidth: iconOnly ? 48 : 100
                            glyph: "playlists"
                            quiet: true
                        }
                        AppButton {
                            objectName: "quickLibraryButton"
                            inkPalette: window.shellTheme.interfaceStyle.leftInk
                            theme: window.shellTheme
                            text: "快速选歌"
                            visible: presentationViewModel.currentSurface === "home"
                            selected: presentationViewModel.leftPanel && presentationViewModel.navigationLocation === "player"
                            Accessible.name: text
                            onClicked: window.browse("player")
                            QonicTip { message: parent.text; theme: window.shellTheme; requested: parent.hovered && parent.iconOnly && !parent.selected }
                            iconOnly: window.width < 1260
                            Layout.preferredWidth: iconOnly ? 48 : 100
                            glyph: "search"
                            quiet: true
                        }
                        AppButton {
                            // Keep the automation ID. In-page arrows and Escape still navigate one level.
                            objectName: "workspaceBack"
                            theme: window.shellTheme
                            visible: presentationViewModel.currentSurface !== "home"
                            text: "主页"
                            onClicked: window.leavePlaylist(() => {
                                presentationViewModel.clearStage()
                                contentHost.forceActiveFocus()
                            })
                            Layout.preferredWidth: 40
                            glyph: "home"
                            iconOnly: true
                            Accessible.name: "回到播放主页"
                            QonicTip { message: parent.Accessible.name; theme: window.shellTheme }
                            quiet: true
                        }
                        Button {
                            id: accountButton
                            objectName: "accountOpen"
                            visible: libraryPage.showAccount
                            readonly property var info: visible && libraryPage.catalogHost && libraryPage.catalogHost.account
                                                        ? libraryPage.catalogHost.account.state : ({})
                            Layout.preferredWidth: Math.min(accountIdentity.implicitWidth + 16,
                                window.width < 1260 ? 119 : 150)
                            Layout.minimumWidth: 0
                            implicitHeight: 36
                            horizontalPadding: 7
                            verticalPadding: 4
                            hoverEnabled: true
                            Accessible.name: info.signed ? "查看来源账号设置" : "登录音乐源"
                            background: Rectangle {
                                radius: theme.buttonRadius
                                color: accountButton.hovered ? theme.hover : "transparent"
                                border.width: accountButton.visualFocus ? 1 : 0
                                border.color: theme.accent
                            }
                            contentItem: SourceIdentity {
                                id: accountIdentity
                                theme: window.shellTheme
                                info: accountButton.info
                            }
                            QonicTip { message: accountButton.Accessible.name; theme: window.shellTheme }
                            onClicked: {
                                if (info.signed) {
                                    window.changeSurface("settings", () => {
                                        presentationViewModel.openSurface("settings")
                                        settingsPage.navigate(7)
                                    })
                                } else {
                                    window.sceneHost.leaveScene()
                                    libraryPage.openPersonal()
                                }
                            }
                        }
                        Item { Layout.fillWidth: true }
                    }
                }
                Item {
                    id: customTitleBar
                    objectName: "customTitleBar"
                    visible: !window.showingSceneTools
                    opacity: integratedHeader.toolsOpacity
                    Layout.minimumWidth: 18
                    Layout.preferredWidth: 180
                    Layout.fillWidth: true
                    Layout.fillHeight: true

                    MouseArea {
                        anchors.fill: parent
                        // The mini title and logo share the drag region left of the volume controls.
                        acceptedButtons: Qt.LeftButton
                        onPressed: function(mouse) {
                            if (desktopViewModel.fullscreen || !window.startSystemMove())
                                mouse.accepted = false
                        }
                        onDoubleClicked: window.toggleMaximized()
                    }

                    LibrarySearchField {
                        id: globalSearch
                        objectName: "globalSearch"
                        header: true
                        theme: window.shellTheme
                        visible: !desktopViewModel.miniPlayer
                        property bool online: false
                        property string scopeId: ""
                        readonly property var options: libraryPage.sourceRows.filter(row => row.available && row.search)
                        readonly property bool available: options.length > 0
                        readonly property var choice: scopeId ? options.find(row => row.id === scopeId) || null
                                                            : options[0] || null
                        readonly property var browser: choice && libraryPage.sources
                                                       ? libraryPage.sources.browser(choice.id) : null
                        readonly property string sourceName: choice ? choice.name : ""
                        onChoiceChanged: {
                            if (scopeId && !choice) {
                                searchResults.close()
                                online = false
                            }
                        }
                        readonly property real halfSpace: Math.min(window.width / 2 - parent.x,
                            parent.x + parent.width - window.width / 2)
                        width: Math.min(366, Math.max(0, parent.width - 24), Math.max(184, 2 * halfSpace - 8))
                        height: 36
                        x: Math.max(0, Math.min(parent.width - width,
                            (window.width - width) / 2 - customTitleBar.x))
                        anchors.verticalCenter: parent.verticalCenter
                        showSearchIcon: false
                        leftPadding: available ? scopeButton.width + 6 : 12
                        rightPadding: 36
                        maximumLength: online ? 96 : 256
                        placeholderText: width < 260 ? "搜索歌曲" : online ? "搜索 " + sourceName + " 歌曲" : "搜索歌曲、艺人、专辑"
                        Accessible.name: online ? "全局搜索 " + sourceName + " 歌曲" : "全局搜索本地音乐"
                        function submit() {
                            forceActiveFocus()
                            searchResults.submit()
                        }
                        function chooseScope(key) {
                            searchResults.reset()
                            searchResults.close()
                            searchResults.category = "track"
                            scopeId = key
                            online = !!key && !!choice
                            forceActiveFocus()
                            if (!online && text.trim()) searchResults.edited()
                        }
                        onTextEdited: searchResults.edited()
                        Keys.onPressed: event => {
                            if (inputMethodComposing || !(event.modifiers & Qt.ControlModifier)
                                    || (event.key !== Qt.Key_Return && event.key !== Qt.Key_Enter)) return
                            event.accepted = true
                            if (!event.isAutoRepeat) searchResults.inLibrary()
                        }
                        onAccepted: {
                            if (searchResults.visible && searchResults.hasSelection && text.trim() === searchResults.query)
                                searchResults.activate(searchResults.currentIndex, false)
                            else submit()
                        }
                        Keys.onDownPressed: event => {
                            if (inputMethodComposing) { event.accepted = false; return }
                            if (searchResults.visible) searchResults.move(1)
                            else submit()
                        }
                        Keys.onUpPressed: event => {
                            if (inputMethodComposing) { event.accepted = false; return }
                            if (searchResults.visible) searchResults.move(-1)
                        }
                        Keys.onEscapePressed: event => {
                            if (inputMethodComposing) { event.accepted = false; return }
                            if (!searchResults.visible && window.musicTools) window.presentMusicTools(false)
                            else searchResults.dismiss()
                        }
                        onVisibleChanged: if (!visible && searchResults) searchResults.close()
                        GlobalSearchResults {
                            id: searchResults
                            field: globalSearch
                            // Only shorten a tall result list when it would cover feedback.
                            bottomLimit: notificationHost.visible && notificationHost.lower
                                ? notificationHost.y - theme.spaceSm : window.height
                            theme: window.shellTheme
                            library: window.appLibraryViewModel
                            player: window.appPlayerViewModel
                            catalog: globalSearch.browser
                            onLibraryRequested: (online, text, section, selected, first, key, anchor, detail) => {
                                const origin = globalSearch.browser
                                window.leavePlaylist(() => {
                                    if (online && (!origin || origin !== globalSearch.browser
                                            || !libraryPage.sources.select(origin.sourceId))) return
                                    window.sceneHost.leaveScene()
                                    libraryPage.takeSearch(online, text, section, selected, first, key, anchor, detail)
                                })
                            }
                            onDismissed: {
                                // Closing song results leaves the music row open.
                                // Never focus the hidden editor in the borrowed scene.
                                const owner = window.musicTools ? globalSearch : window.borrowed ? sceneSlot : contentHost
                                owner.forceActiveFocus(Qt.MouseFocusReason)
                            }
                        }
                        AppButton {
                            id: scopeButton
                            inkPalette: globalSearch.inkPalette
                            objectName: "globalSearchSource"
                            visible: globalSearch.available
                            anchors.left: parent.left
                            anchors.verticalCenter: parent.verticalCenter
                            width: globalSearch.online && globalSearch.choice && !globalSearch.choice.managed
                                   ? Math.min(128, Math.max(64, globalSearch.width * .39)) : 68
                            height: 32
                            theme: window.shellTheme
                            quiet: true
                            text: globalSearch.online ? globalSearch.sourceName : "本地"
                            leftPadding: 5
                            rightPadding: 20
                            contentItem: Text {
                                text: scopeButton.text
                                textFormat: Text.PlainText
                                font.pixelSize: scopeButton.theme.typeControl
                                font.weight: Font.Medium
                                color: scopeButton.textColor
                                horizontalAlignment: Text.AlignHCenter
                                verticalAlignment: Text.AlignVCenter
                                elide: Text.ElideRight
                            }
                            QonicTip {
                                theme: scopeButton.theme
                                message: globalSearch.online && globalSearch.choice && globalSearch.choice.owner
                                         ? scopeButton.text + " · " + globalSearch.choice.owner : ""
                            }
                            Glyph {
                                anchors.right: parent.right
                                anchors.rightMargin: 6
                                anchors.verticalCenter: parent.verticalCenter
                                width: 12; height: 12
                                kind: "down"
                                ink: scopeButton.inkPalette.secondaryText
                            }
                            Accessible.name: "搜索范围，" + text
                            onClicked: {
                                searchResults.close()
                                scopeMenu.popupAtPoint(globalSearch, 0, searchResults.y)
                            }
                            MusicSourceMenu {
                                id: scopeMenu
                                // A cancelled menu returns focus to its opener inside the text field.
                                // A chosen source instead focuses the editor for the next query.
                                onClosed: Qt.callLater(function() {
                                    if (!scopeMenu.visible && scopeButton.activeFocus)
                                        contentHost.forceActiveFocus(Qt.OtherFocusReason)
                                })
                                theme: window.shellTheme
                                implicitWidth: globalSearch.options.length > 1 ? 248 : 184
                                entries: globalSearch.options
                                includeLocal: true
                                onChosen: key => globalSearch.chooseScope(key)
                                background: PanelSurface {
                                    objectName: "globalSourceMaterial"
                                    overContent: true
                                    paletteTheme: scopeMenu.theme
                                    radius: paletteTheme.surfaceRadius
                                }
                            }
                        }
                        AppButton {
                            anchors.right: parent.right
                            anchors.verticalCenter: parent.verticalCenter
                            width: 34
                            height: 32
                            theme: window.shellTheme
                            quiet: true
                            iconOnly: true
                            glyph: "search"
                            inkPalette: globalSearch.inkPalette
                            text: "搜索"
                            Accessible.name: text
                            onClicked: globalSearch.submit()
                            QonicTip {
                                theme: window.shellTheme
                                message: globalSearch.online ? "提交后将搜索词发送给 " + globalSearch.sourceName : window.shortcutHint("全局搜索", "globalSearch")
                            }
                        }
                    }
                }

                AppButton {
                    id: musicSwitch
                    objectName: "sceneMusicTools"
                    visible: window.integrated
                    theme: window.shellTheme
                    text: window.musicTools ? "收起" : "音乐导航"
                    glyph: window.musicTools ? "back" : "player"
                    quiet: true
                    selected: window.musicTools
                    Layout.preferredWidth: 96
                    Accessible.name: window.musicTools ? "收起音乐导航" : "音乐库、歌单和搜歌"
                    QonicTip {
                        theme: window.shellTheme
                        message: window.musicTools ? "收起音乐导航  Esc" : window.shortcutHint(parent.Accessible.name, "globalSearch")
                    }
                    onClicked: window.presentMusicTools(!window.musicTools)
                }

                RowLayout {
                    objectName: "globalUtilityArea"
                    Layout.minimumHeight: integratedHeader.height
                    Layout.maximumHeight: integratedHeader.height
                    visible: !desktopViewModel.miniPlayer
                    Layout.fillHeight: true
                    spacing: window.integrated ? 1 : window.width < 1300 ? 2 : 6
                    Item {
                        Layout.preferredWidth: window.integrated ? 34 : window.width < 1260 ? 40 : 86
                        Layout.preferredHeight: theme.controlHeight
                        AppButton {
                            objectName: "quickVisualButton"
                            inkPalette: window.shellTheme.interfaceStyle.headerInk
                            theme: window.shellTheme
                            text: "视觉"
                            iconOnly: window.integrated || window.width < 1260
                            QonicTip { theme: window.shellTheme; message: parent.text; requested: parent.hovered && parent.iconOnly }
                            visible: presentationViewModel.currentSurface === "home"
                            selected: presentationViewModel.activeContext === "visual"
                            onClicked: presentationViewModel.openImmersiveContext("visual")
                            glyph: "visual"
                            quiet: true
                            anchors.fill: parent
                        }
                    }
                    AppButton {
                        objectName: "settingsSurfaceButton"
                        inkPalette: window.shellTheme.interfaceStyle.headerInk
                        text: "设置"
                        selected: presentationViewModel.currentSurface === "settings"
                        theme: window.shellTheme
                        Accessible.name: "打开设置"
                        onClicked: window.changeSurface("settings", () => presentationViewModel.toggleSurface("settings"))
                        iconOnly: window.integrated || window.width < 1260
                        QonicTip { theme: window.shellTheme; message: parent.text; requested: parent.hovered && parent.iconOnly }
                        Layout.preferredWidth: window.integrated ? 34 : iconOnly ? 40 : 70
                        glyph: "settings"
                        quiet: true
                    }
                    Rectangle {
                        Layout.leftMargin: 5
                        Layout.rightMargin: 5
                        implicitWidth: 1
                        implicitHeight: 19
                        color: theme.interfaceStyle.headerInk.border
                    }
                    HeaderIcon {
                        objectName: "immersionButton"
                        text: stage.immersive ? "切换到日常模式" : "进入沉浸模式"
                        hint: window.shortcutHint(text, "immersion")
                        glyph: "immersion"
                        selected: stage.immersive
                        onClicked: { window.sceneHost.leaveScene(); stage.toggle() }
                    }
                    // Locking is unavailable during the loan. Ordinary layouts keep their slot.
                    Item {
                        visible: !window.integrated
                        Layout.preferredWidth: 40
                        Layout.preferredHeight: theme.controlHeight
                        HoverHandler {
                            id: lockHint
                            enabled: !stage.immersive
                        }
                        QonicTip { message: window.shortcutHint("进入沉浸模式后可锁定", "lock"); theme: window.shellTheme; requested: lockHint.hovered && !stage.immersive && stage.topShown }
                        HeaderIcon {
                            objectName: "lockStageButton"
                            anchors.fill: parent
                            enabled: stage.immersive && !window.borrowed
                            text: stage.locked ? "解除沉浸锁定" : "锁定沉浸舞台"
                            hint: window.shortcutHint(text, "lock") + "    ·    双击或 Esc 解锁"
                            glyph: stage.locked ? "locked" : "unlocked"
                            selected: stage.locked
                            onClicked: stage.locked ? stage.unlock() : stage.lock()
                        }
                    }
                    HeaderIcon {
                        objectName: "fullscreenButton"
                        text: desktopViewModel.fullscreen ? "退出全屏" : "进入全屏"
                        hint: window.shortcutHint(text, "fullscreen")
                        glyph: desktopViewModel.fullscreen ? "exitFullscreen" : "fullscreen"
                        selected: desktopViewModel.fullscreen
                        onClicked: desktopViewModel.toggleFullscreen(window)
                    }
                    HeaderIcon {
                        objectName: "floatingPlayerButton"
                        text: desktopViewModel.miniPlayer ? "返回完整窗口" : "浮窗播放器"
                        hint: window.shortcutHint(text, "mini")
                        glyph: "mini"
                        onClicked: desktopViewModel.toggleMiniPlayer(window)
                    }
                    Rectangle {
                        Layout.leftMargin: 8
                        implicitWidth: 1
                        implicitHeight: 19
                        color: theme.interfaceStyle.headerInk.border
                    }
                }

                Item {
                    id: windowControlsArea
                    Layout.rightMargin: theme.headerEndInset
                    objectName: "windowControlsArea"
                    Layout.fillHeight: true
                    Layout.preferredWidth: theme.windowControlHitWidth * 3
                    Layout.minimumWidth: Layout.preferredWidth
                    Layout.maximumWidth: Layout.preferredWidth

                    GridLayout {
                        parent: desktopViewModel.miniPlayer ? playerBar.miniControlsSlot : windowControlsArea
                        anchors.fill: parent
                        columns: desktopViewModel.miniPlayer && playerBar.miniStyle === "strip" ? 1 : 3
                        columnSpacing: 0
                        rowSpacing: 0

                        WindowControlButton {
                            objectName: "windowMinimizeButton"
                            QonicTip { message: parent.Accessible.name; theme: window.shellTheme; requested: parent.hovered }
                            Layout.preferredWidth: desktopViewModel.miniPlayer ? 28 : theme.windowControlHitWidth
                            Layout.preferredHeight: desktopViewModel.miniPlayer ? 26 : theme.titleBarHeight
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            operation: "minimize"
                            theme: window.shellTheme
                            Accessible.name: "最小化窗口"
                            onClicked: window.showMinimized()
                        }
                        WindowControlButton {
                            objectName: "windowMaximizeButton"
                            QonicTip { message: parent.Accessible.name; theme: window.shellTheme; requested: parent.hovered }
                            Layout.preferredWidth: desktopViewModel.miniPlayer ? 28 : theme.windowControlHitWidth
                            Layout.preferredHeight: desktopViewModel.miniPlayer ? 26 : theme.titleBarHeight
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            operation: desktopViewModel.miniPlayer || window.maximized || desktopViewModel.fullscreen ? "restore" : "maximize"
                            theme: window.shellTheme
                            Accessible.name: desktopViewModel.miniPlayer ? "返回完整窗口"
                                             : desktopViewModel.fullscreen ? "退出全屏" : window.maximized ? "还原窗口" : "最大化窗口"
                            onClicked: window.toggleMaximized()
                        }
                        WindowControlButton {
                            objectName: "windowCloseButton"
                            QonicTip { message: parent.Accessible.name + "  Alt+F4"; theme: window.shellTheme; requested: parent.hovered }
                            Layout.preferredWidth: desktopViewModel.miniPlayer ? 28 : theme.windowControlHitWidth
                            Layout.preferredHeight: desktopViewModel.miniPlayer ? 26 : theme.titleBarHeight
                            Layout.fillWidth: true
                            Layout.fillHeight: true
                            operation: "close"
                            danger: true
                            theme: window.shellTheme
                            Accessible.name: "关闭窗口"
                            onClicked: window.close()
                        }
                    }
                }
            }
        }

        Item {
            id: contentHost
            objectName: "appContentHost"
            visible: !desktopViewModel.miniPlayer
            enabled: !window.borrowed
            opacity: window.borrowed ? 0 : 1
            Layout.fillWidth: true
            Layout.fillHeight: !desktopViewModel.miniPlayer
            Layout.leftMargin: desktopViewModel.miniPlayer ? 0 : theme.windowMargin
            Layout.rightMargin: desktopViewModel.miniPlayer ? 0 : theme.windowMargin
            Layout.bottomMargin: desktopViewModel.miniPlayer
                                 ? 0
                                 : theme.majorSectionSpacing
            Layout.maximumHeight: desktopViewModel.miniPlayer ? 0 : 16777215
            property real surfaceTransitionProgress: 1
            property int activeTransitionId: 0

            readonly property bool leftRequested: presentationViewModel.currentSurface === "home"
                                                && presentationViewModel.leftPanel
            property real leftProgress: leftRequested ? 1 : 0
            readonly property bool compactLibrary: presentationViewModel.currentSurface === "home"
                                                  && (leftRequested || leftProgress > 0.001)
            Behavior on leftProgress {
                enabled: !presentationViewModel.reducedMotion && presentationViewModel.currentSurface === "home"
                NumberAnimation { duration: theme.spatialMotionDuration; easing.type: Easing.InOutCubic }
            }
            readonly property bool canPair: width >= theme.browsePanelWidth + theme.sessionPanelWidth
                                             + 2 * theme.panelGap + theme.minimumStageWidth
            onCanPairChanged: presentationViewModel.allowDual(canPair)
            Component.onCompleted: presentationViewModel.allowDual(canPair)

            function surfaceVisible(surface) {
                return presentationViewModel.currentSurface === surface
                    || (presentationViewModel.surfaceTransitionState === "opening"
                        && presentationViewModel.transitionSourceSurface === surface)
            }

            function surfaceOpacity(surface) {
                if (presentationViewModel.currentSurface === surface)
                    return presentationViewModel.surfaceTransitionState === "opening"
                           ? surfaceTransitionProgress : 1
                if (presentationViewModel.transitionSourceSurface === surface)
                    return 1 - surfaceTransitionProgress
                return 0
            }

            function surfaceProgress(surface) {
                if (presentationViewModel.currentSurface === surface)
                    return presentationViewModel.surfaceTransitionState === "opening"
                           ? surfaceTransitionProgress : 1
                if (presentationViewModel.transitionSourceSurface === surface)
                    return 1 - surfaceTransitionProgress
                return 0
            }

            function libraryProgress() {
                return Math.max(
                    surfaceProgress("library"),
                    surfaceProgress("queue"),
                    surfaceProgress("playlist"),
                    surfaceProgress("album"),
                    surfaceProgress("artist")
                )
            }

            function startSurfaceTransition() {
                activeTransitionId = presentationViewModel.transitionId
                surfaceTransitionProgress = 0
                surfaceTransitionAnimation.restart()
            }

            NumberAnimation {
                id: surfaceTransitionAnimation
                target: contentHost
                property: "surfaceTransitionProgress"
                from: 0
                to: 1
                duration: presentationViewModel.reducedMotion
                          ? 0 : theme.surfaceTransitionDuration
                easing.type: Easing.InOutCubic
                onFinished: presentationViewModel.completeSurfaceTransition(
                    contentHost.activeTransitionId)
            }

            Connections {
                target: presentationViewModel
                function onSurfaceTransitionChanged() {
                    if (presentationViewModel.surfaceTransitionState === "opening")
                        contentHost.startSurfaceTransition()
                    else
                        contentHost.surfaceTransitionProgress = 1
                }
            }

            ImmersiveHome {
                id: immersiveHome
                extension: settingsPage.extension
                onCoreStrike: serial => space.strike(serial)
                // Reserve both control lanes even while they fade. Only a mode
                // change can shift the optical center, never an edge reveal.
                stageCenterY: stage.immersive ? window.height / 2 - contentHost.y
                                              : height / 2 + theme.musicCoreOpticalYOffset
                bannerActive: stage.bannerActive
                composition: calibrationPreview ? "center" : window.compositionKey
                raveLyricTop: raveScene.core ? raveScene.core.lyricTop : 0
                showStageLabels: !window.separateCore && composition === "center" && (!stage.immersive || stage.topShown)
                workspaceHost: sessionLoader
                objectName: "immersiveHomeSurface"
                anchors.fill: parent
                anchors.leftMargin: contentHost.leftProgress * (theme.browsePanelWidth + theme.panelGap)
                leftInsetActive: contentHost.compactLibrary
                desktop: window.appDesktopViewModel
                ecosystem: window.appEcosystemViewModel
                onAppearanceRequested: function(spatial) { window.openAppearance(spatial) }
                onRhythmSettingsRequested: {
                    settingsPage.navigate(3)
                    if (presentationViewModel.currentSurface === "settings" && presentationViewModel.workspaceContext)
                        presentationViewModel.back()
                    else
                        window.leavePlaylist(() => presentationViewModel.openSurface("settings"))
                }
                theme: inWorkspace ? window.shellTheme : window.drawerTheme
                stageTheme: window.shellTheme
                viewModel: window.appPlayerViewModel
                presentationState: window.appPresentationViewModel
                libraryViewModel: window.appLibraryViewModel
                visualAnalysisState: window.appVisualAnalysisViewModel
                rhythmAnalysisState: window.appRhythmAnalysisViewModel
                settingsViewModel: window.appSettingsViewModel
                backdropVisible: false
                enabled: !window.borrowed && presentationViewModel.currentSurface === "home"
                visible: !window.borrowed && contentHost.surfaceVisible("home")
                // Render the real scene from frame one. A single veil composites
                // the finished disc and its masks, never each child independently.
                opacity: contentHost.surfaceOpacity("home")
                scale: 1 - contentHost.libraryProgress() * 0.012
                transformOrigin: Item.Center
            }

            Item {
                id: libraryRevealHost
                objectName: "libraryRevealHost"
                anchors.left: parent.left
                anchors.top: parent.top
                readonly property real inset: contentHost.compactLibrary ? theme.glassMix * Math.min(26, Math.max(8, (parent.height - 480) * .09)) : 0
                anchors.topMargin: inset
                anchors.leftMargin: contentHost.compactLibrary ? 10 * theme.glassMix - 46 * (1-contentHost.leftProgress) : 0
                opacity: contentHost.compactLibrary ? contentHost.leftProgress : 1
                enabled: !contentHost.compactLibrary || contentHost.leftRequested
                width: contentHost.compactLibrary ? theme.browsePanelWidth - 10 * theme.glassMix : parent.width
                height: parent.height * (contentHost.compactLibrary ? 1 : contentHost.libraryProgress()) - 2 * inset
                clip: !contentHost.compactLibrary
                visible: contentHost.compactLibrary || contentHost.libraryProgress() > 0.001
                         || presentationViewModel.currentSurface === "library"
                         || presentationViewModel.currentSurface === "queue"

                PanelSurface {
                    objectName: "quickLibraryMaterial"
                    anchors.fill: parent
                    visible: contentHost.compactLibrary
                    paletteTheme: window.shellTheme
                }
                RowLayout {
                    visible: contentHost.compactLibrary
                    anchors.left: parent.left
                    anchors.right: parent.right
                    anchors.top: parent.top
                    anchors.margins: 8
                    Label {
                        objectName: "quickLibraryTitle"
                        Layout.leftMargin: 10
                        Layout.fillWidth: true
                        font.pixelSize: 18
                        text: presentationViewModel.navigationLocation === "playlists" ? "快捷歌单" : "快速选歌"
                        color: window.drawerTheme.primaryText
                        font.weight: Font.DemiBold
                    }
                    Item {
                        id: quickSourceHost
                        visible: libraryPage.sourceVisible
                        Layout.preferredWidth: 184
                        Layout.preferredHeight: 34
                    }
                    AppButton {
                        readonly property bool playlist: presentationViewModel.navigationLocation === "playlists"
                        objectName: playlist ? "expandQuickPlaylist" : "expandQuickLibrary"
                        theme: window.drawerTheme
                        text: playlist ? "展开歌单" : "展开音乐库"
                        QonicTip { message: parent.text; theme: window.shellTheme }
                        Accessible.name: text
                        iconOnly: true
                        glyph: "expand"
                        implicitWidth: 36
                        quiet: true
                        onClicked: {
                            if (libraryPage.catalogVisible) libraryPage.expandOnline()
                            else if (playlist) window.changeSurface("playlist", () => presentationViewModel.openSurface("playlist"))
                            else window.leavePlaylist(() => {
                                libraryPage.externalSelected = false
                                presentationViewModel.openSurface("library")
                            })
                        }
                    }
                    AppButton {
                        theme: window.drawerTheme
                        objectName: "closeLibraryPanel"
                        iconOnly: true
                        glyph: "close"
                        implicitWidth: 36
                        QonicTip { message: parent.text; theme: window.shellTheme; requested: parent.hovered }
                        text: "关闭"
                        quiet: true
                        onClicked: window.browse(presentationViewModel.navigationLocation)
                    }
                }

                LibraryPage {
                    id: libraryPage
                    catalogRoot: typeof externalCatalog !== "undefined" ? externalCatalog : null
                    guardLeave: action => window.leavePlaylist(action)
                    preferences: window.appSettingsViewModel
                    objectName: "librarySurface"
                    compact: contentHost.compactLibrary
                    quickSourceSlot: quickSourceHost
                    fullSidebarVisible: !compact && contentHost.surfaceVisible("library")
                    x: compact ? 13 : 0
                    width: parent.width - 2 * x
                    height: compact ? parent.height - 62 : contentHost.height
                    y: compact ? 54 : -theme.libraryRevealDistance
                       * (1 - contentHost.libraryProgress())
                    theme: compact ? window.drawerTheme : window.shellTheme
                    viewModel: window.appPlayerViewModel
                    presentationState: window.appPresentationViewModel
                    libraryViewModel: window.appLibraryViewModel
                    ecosystemViewModel: window.appEcosystemViewModel
                    desktopViewModel: window.appDesktopViewModel
                    enabled: !presentationViewModel.workspaceContext && (compact
                             || presentationViewModel.currentSurface === "library"
                             || presentationViewModel.currentSurface === "queue"
                             || presentationViewModel.currentSurface === "playlist"
                             || presentationViewModel.currentSurface === "album"
                             || presentationViewModel.currentSurface === "artist")
                    opacity: compact ? 1 : contentHost.libraryProgress()
                }
            }

            Item {
                id: settingsRevealHost
                objectName: "settingsRevealHost"
                width: parent.width
                height: parent.height
                visible: contentHost.surfaceVisible("settings")
                opacity: contentHost.surfaceOpacity("settings")
                y: theme.secondarySurfaceRevealDistance
                   * (1 - contentHost.surfaceProgress("settings"))

                SettingsPage {
                    library: window.appLibraryViewModel
                    id: settingsPage
                    onAboutRequested: aboutQonic.open()
                    extensionModel: window.appPresentationViewModel.extensions
                    extension: typeof qonicSettingsExtension !== "undefined" ? qonicSettingsExtension : null
                    catalog: libraryPage.catalogHost
                    onAccountBrowseRequested: {
                        if (!libraryPage.catalogHost || !libraryPage.sources.select(libraryPage.catalogHost.sourceId)) return
                        libraryPage.externalSelected = true
                        presentationViewModel.openSurface("library")
                        Qt.callLater(() => libraryPage.openPersonal())
                    }
                    player: window.appPlayerViewModel
                    objectName: "settingsSurface"
                    anchors.fill: parent
                    theme: theme
                    settingsViewModel: window.appSettingsViewModel
                    enabled: presentationViewModel.currentSurface === "settings" && !presentationViewModel.workspaceContext
                }
            }

            Rectangle {
                anchors.fill: parent
                color: "#53070b13"
                visible: !!presentationViewModel.workspaceContext
                radius: theme.largeSurfaceRadius
            }
            Item {
                id: sessionLoader
                anchors.fill: parent
                visible: !desktopViewModel.miniPlayer
            }

            PanelDismissArea {
                id: panelDismiss
                anchors.fill: parent
                navigation: window.appPresentationViewModel
                leftPanel: libraryRevealHost
                rightPanel: immersiveHome.contextPanel
                lyricReturn: immersiveHome.enabled && presentationViewModel.activeContext === "visual"
                             && !presentationViewModel.workspaceContext ? immersiveHome.raveReturnButton : null
                animating: contentHost.compactLibrary || immersiveHome.contextRevealProgress > 0
                popupOpen: shortcutInputGuard.popupFocused || searchResults.visible
                    || (shortcutInputGuard.focused instanceof ComboBox && shortcutInputGuard.focused.popup.visible)
                onDismissRequested: window.dismissTopPanel()
            }

            ColumnLayout {
                z: 5
                anchors.left: parent.left
                anchors.right: parent.right
                anchors.top: parent.top
                anchors.margins: theme.majorSectionSpacing
                spacing: 6

                Label {
                    Layout.fillWidth: true
                    visible: presentationViewModel.presentationFeedback.length > 0
                    text: presentationViewModel.presentationFeedback
                    color: theme.error
                    wrapMode: Text.Wrap
                }
            }
        }

        Item {
            id: playerBarHost
            enabled: desktopViewModel.miniPlayer || stage.bottomShown
            opacity: window.appDesktopViewModel.miniPlayer || (preparation.paintTransport && !startup.parked) ? 1
                     : enabled ? (startup.opening ? startup.opening.transport : stage.phase === "relaxed" && !theme.echoInk && !theme.raveOnStage ? 0.72 : 1) : 0
            Behavior on opacity { enabled: !startup.active && !desktopViewModel.miniPlayer; NumberAnimation { duration: presentationViewModel.reducedMotion ? 0 : 310 } }
            objectName: "playerBarHost"
            Layout.fillWidth: true
            Layout.fillHeight: desktopViewModel.miniPlayer
            Layout.leftMargin: desktopViewModel.miniPlayer ? 0 : theme.windowMargin
            Layout.rightMargin: desktopViewModel.miniPlayer ? 0 : theme.windowMargin
            Layout.bottomMargin: desktopViewModel.miniPlayer ? 0 : 16
            implicitHeight: playerBar.implicitHeight
            Layout.preferredHeight: implicitHeight

            PlayerBar {
                id: playerBar
                visible: playerBarHost.opacity > 0
                objectName: "persistentPlayerBar"
                anchors.fill: parent
                theme: theme
                viewModel: window.appPlayerViewModel
                libraryViewModel: window.appLibraryViewModel
                presentationState: window.appPresentationViewModel
                compact: desktopViewModel.miniPlayer
                miniStyle: window.appSettingsViewModel.miniPlayerStyle
                miniHeight: desktopViewModel.miniWindowHeight
                rootWindow: window
                artworkTransitionActive: false
                Binding on color {
                    when: window.integrated && !theme.interfaceStyle.active
                    value: "#62061020"
                    restoreMode: Binding.RestoreBindingOrValue
                }
                Binding on border.color {
                    when: window.integrated && !theme.interfaceStyle.active
                    value: "#29bad4ff"
                    restoreMode: Binding.RestoreBindingOrValue
                }
            }

        }
    }

    Loader {
        anchors.fill: parent
        active: !!settingsPage.extension && !!settingsPage.extension.startupUrl && !startup.active
                && window.visible && window.visibility !== Window.Minimized && !desktopViewModel.miniPlayer
        function syncSource() {
            if (active && !source.toString())
                setSource(settingsPage.extension.startupUrl, { manager: settingsPage.extension, theme: window.shellTheme })
        }
        onActiveChanged: syncSource()
        Component.onCompleted: syncSource()
    }
    Connections {
        target: settingsPage.extension
        function onNotice(message) { notificationHost.present("settings-extension", message, true) }
    }
    // Keep feedback out of both the layout and the user's active search.
    TransientNotification {
        id: notificationHost
        objectName: "notificationHost"
        z: 20
        anchors.horizontalCenter: parent.horizontalCenter
        readonly property bool lower: globalSearch.activeFocus || searchResults.visible
                                      || scopeMenu.visible || fullscreenExit.running
        readonly property real bottomInset: window.height - playerBarHost.y + theme.spaceMd
        y: lower ? window.height - bottomInset - height
                 : stage.topShown ? integratedHeader.height + theme.spaceSm : 20
        width: Math.min(implicitWidth, theme.transientNotificationMaxWidth,
                        Math.max(220, contentHost.width - theme.space2Xl))
        theme: window.shellTheme
        reducedMotion: presentationViewModel.reducedMotion
        enabledForWindow: !desktopViewModel.miniPlayer
        onDismissed: function(source, message) {
            window.clearNotificationFeedback(source, message)
        }
        onReplaced: function(source, message) {
            window.clearNotificationFeedback(source, message)
        }
    }

    ExtensionNotice {
        id: extensionNotification
        interfaceStyle: theme.interfaceStyle
        z: 19
        anchors.right: parent.right
        anchors.rightMargin: theme.spaceXl
        // Keep the target still when pointing at the top reveals immersive controls.
        y: integratedHeader.height + theme.spaceMd
        // Observe both layout positions. Mapping alone does not notify on a resize.
        readonly property real reserved: !active ? 0 : Math.max(
            searchResults.visible ? customTitleBar.x + globalSearch.x + searchResults.x + searchResults.width : 0,
            notificationHost.visible && !notificationHost.lower ? notificationHost.x + notificationHost.width : 0)
        readonly property real room: window.width - anchors.rightMargin - reserved - theme.spaceMd
        width: Math.min(325, Math.max(244, room))
        host: window.sceneHost
        shell: window
        reduced: window.appPresentationViewModel.reducedMotion
        permitted: window.visible && window.visibility !== Window.Minimized && !startup.active
                   && !window.borrowed && !window.appDesktopViewModel.miniPlayer
        fits: room >= 244
    }

    // Keep the navigation stack, library viewport and player bar in place.
    // Soften the handoff without holding an extra copy of either stage or
    // delaying the actual scene change. Nothing runs during an ordinary visit.
    Rectangle {
        id: handoff
        objectName: "sceneHandoff"
        anchors.fill: parent
        z: 1.5
        color: "#050c1b"
        opacity: 0
        visible: opacity > 0
        enabled: false
        function shade(target, duration, start = opacity) {
            fade.stop()
            if (!window.allowSceneMotion || start === target) {
                opacity = window.allowSceneMotion ? target : 0
                return
            }
            fade.from = start
            fade.to = target
            fade.duration = duration
            fade.start()
        }
        NumberAnimation { id: fade; target: handoff; property: "opacity"; easing.type: Easing.OutQuad }
    }
    onAllowSceneMotionChanged: if (!allowSceneMotion && handoff) {
        if (toolsIn.running) toolsIn.complete()
        handoff.shade(0, 0)
    }

    // Related artists, albums and fallback artist searches can all reopen
    // the current library, in which case currentSurfaceChanged never fires.
    Connections {
        target: libraryPage.artist
        enabled: window.borrowed
        function onRequested() { window.sceneHost.leaveScene() }
    }
    Connections {
        target: libraryPage.catalogHost
        enabled: window.borrowed
        ignoreUnknownSignals: true
        function onArtistSearchRequested(name) { window.sceneHost.leaveScene() }
    }

    // Clip the interactive scene to the area between the two persistent controls.
    FocusScope {
        id: sceneSlot
        objectName: "extensionStage"
        z: 2
        x: 0
        y: integratedHeader.height
        width: window.width
        height: Math.max(0, playerBarHost.y - y)
        clip: true
        visible: window.borrowed && !desktopViewModel.miniPlayer
        enabled: visible
        property Item previous: null
        property int consent: 0
        readonly property bool exposed: visible && window.visible && window.visibility !== Window.Minimized
            && window.active && !shortcutInputGuard.popupFocused && !searchResults.visible
            && !mainMenu.visible && !aboutQonic.visible && !orderExit.visible && !window.musicTools
        readonly property bool playing: window.appPlayerViewModel.playbackState === "正在播放"
        readonly property bool reduced: window.appPresentationViewModel.reducedMotion
        function sync() {
            if (window.borrowed) window.sceneHost.updateScene(exposed, playing, reduced)
        }
        onExposedChanged: sync()
        onPlayingChanged: sync()
        onReducedChanged: sync()
        onVisibleChanged: if (visible) forceActiveFocus(Qt.OtherFocusReason)
    }
    onBorrowedChanged: {
        if (borrowed) {
            sceneSlot.sync()
        } else {
            handoff.shade(0, 260, .36)
            const previous = sceneSlot.previous
            sceneSlot.previous = null
            if (previous && previous.visible && previous.enabled && !desktopViewModel.miniPlayer)
                previous.forceActiveFocus(Qt.OtherFocusReason)
        }
    }
    Connections {
        target: window.sceneHost
        function onFeedback(message) { notificationHost.present("extensions", message, false) }
        function onDeclined(message) { notificationHost.present("extensions", message, false) }
        function onSceneRequested(request) {
            if (desktopViewModel.miniPlayer || startup.active || stage.locked || orderExit.visible)
                window.sceneHost.rejectScene(request)
            else {
                handoff.shade(.4, 140)
                window.sceneHost.assembleScene(request, sceneSlot, sceneField, sceneTools)
            }
        }
        function onSceneReady(request) {
            if (desktopViewModel.miniPlayer || startup.active || stage.locked || orderExit.visible) {
                window.sceneHost.rejectScene(request)
                return
            }
            // A rejected or broken component must never commit a playlist edit.
            sceneSlot.consent = request
            window.leavePlaylist(() => {
                sceneSlot.consent = 0
                window.sceneHost.acceptScene(request)
            })
        }
        function onSceneChanged() {
            if (!window.sceneHost.scenePending && fade.to > 0) handoff.shade(0, 180)
            if (!window.sceneHost.scenePending && sceneSlot.consent) {
                sceneSlot.consent = 0
                if (orderExit.visible) orderExit.close()
            }
        }
    }

    QonicMainMenu {
        id: mainMenu
        trigger: brandButton
        desktop: window.appDesktopViewModel
        theme: window.shellTheme
        onReturned: keyboard => {
            if (keyboard && brandButton.enabled)
                brandButton.forceActiveFocus(stage.immersive ? Qt.OtherFocusReason : Qt.TabFocusReason)
        }
        onChosen: (destination, revision) => {
            const nav = window.appPresentationViewModel
            if (destination === "video") {
                qonicVideoExport.openPanel()
            } else if (destination === "about") {
                aboutQonic.open()
            } else if (destination.startsWith("command/")) {
                nav.extensions.invoke(destination.substring(8), revision)
            } else if (["settings", "shortcuts", "extensions"].includes(destination)) {
                window.changeSurface("settings", () => {
                    nav.openSurface("settings")
                    if (destination === "shortcuts") settingsPage.openShortcuts()
                    if (destination === "extensions") settingsPage.openExtensions()
                })
            }
        }
    }
    signal desktopExitApproved()
    function desktopFileNotice(message) {
        notificationHost.present("desktop-file", message, true)
    }
    function askDesktopExit() {
        if (desktopViewModel.miniPlayer) desktopViewModel.toggleMiniPlayer(window)
        maintenanceExit.open()
    }
    AccountActionDialog {
        id: maintenanceExit
        theme: window.shellTheme
        heading: "退出 Qonic Player？"
        detail: "收到安装或卸载请求。确认后会保存播放进度并完全退出。如果你没有启动安装程序，请取消。"
        actionText: "保存并退出"
        onConfirmed: window.desktopExitApproved()
    }
    function openDesktopPackage(url) {
        if (orderExit.visible || desktopPreview.running || sceneHost.packageReview.id) {
            desktopFileNotice("请先完成当前确认。")
            return
        }
        if (desktopViewModel.miniPlayer) desktopViewModel.toggleMiniPlayer(window)
        closeBrandPopups()
        changeSurface("settings", () => {
            appPresentationViewModel.openSurface("settings")
            settingsPage.openExtensions()
            desktopPreview.file = url
            desktopPreview.ticks = 0
            desktopPreview.start()
        })
    }
    Timer {
        id: desktopPreview
        property url file
        property int ticks: 0
        interval: 90
        repeat: true
        onTriggered: {
            // The manager is lazy-loaded and first refreshes its package list.
            if (settingsPage.category !== settingsPage.extensionsCategory
                    || window.appPresentationViewModel.currentSurface !== "settings"
                    || window.sceneHost.packageReview.id) {
                stop()
            } else if (settingsPage.extensionReady && !window.sceneHost.busy) {
                stop()
                window.sceneHost.inspectPackage(file)
                Qt.callLater(settingsPage.scrollToCategory)
            } else if (++ticks > 200) {
                stop()
                window.desktopFileNotice("扩展管理尚未就绪，请稍后重新打开文件。")
            }
        }
    }
    QonicAbout {
        id: aboutQonic
        theme: window.shellTheme
        version: window.appPresentationViewModel.productVersion
    }
    function closeBrandPopups() {
        mainMenu.cancel()
        if (aboutQonic.visible) aboutQonic.close()
    }
    Connections {
        target: window
        enabled: mainMenu.visible || aboutQonic.visible
        function onActiveChanged() { if (!window.active) window.closeBrandPopups() }
        function onVisibilityChanged() { window.closeBrandPopups() }
        function onScreenChanged() { window.closeBrandPopups() }
        function onWidthChanged() { window.closeBrandPopups() }
        function onHeightChanged() { window.closeBrandPopups() }
    }
    Connections {
        target: window.appPresentationViewModel
        function onCurrentSurfaceChanged() {
            window.sceneHost.leaveScene()
            window.closeBrandPopups()
        }
    }
    Connections {
        target: window.appDesktopViewModel
        function onMiniPlayerChanged() {
            if (window.sceneHost.scenePending) window.sceneHost.leaveScene()
            window.closeBrandPopups()
        }
    }
    Connections {
        target: stage
        function onLockedChanged() { if (stage.locked) window.closeBrandPopups() }
    }
    Connections {
        target: startup
        function onActiveChanged() { if (startup.active) window.closeBrandPopups() }
    }
    Connections {
        target: searchResults
        function onAboutToShow() { mainMenu.cancel() }
    }

    function clearNotificationFeedback(source, message) {
        if (source === "desktop" && desktopViewModel.feedback === message)
            desktopViewModel.clearFeedback()
        else if (source === "audio-output"
                 && playerViewModel.audioOutputFeedback === message)
            playerViewModel.clearAudioOutputFeedback()
        else if (source === "queue"
                 && playerViewModel.importFeedback === message)
            playerViewModel.clearImportFeedback()
        else if (source === "library"
                 && libraryViewModel.feedback === message)
            libraryViewModel.clearFeedback()
        else if (source === "ecosystem" && ecosystemViewModel.feedback === message)
            ecosystemViewModel.clearFeedback()
    }

    Connections {
        target: desktopViewModel
        function onFeedbackChanged() {
            if (desktopViewModel.feedback.length > 0)
                notificationHost.present("desktop", desktopViewModel.feedback)
        }
    }

    SourcePanel {
        popup: true
        active: !!libraryPage.catalogHost && !!libraryPage.catalogHost.edits
        panel: libraryPage.sources && libraryPage.sources.panels.dialogs || null
        initial: () => ({theme: Qt.binding(() => window.shellTheme), edits: libraryPage.catalogHost.edits})
    }

    Connections {
        target: libraryPage.catalogHost && libraryPage.catalogHost.account || null
        ignoreUnknownSignals: true
        function onActionBlocked(message) {
            notificationHost.present("account", message)
        }
        function onSessionNotice(message) {
            notificationHost.present("account", message)
        }
    }

    Connections {
        target: libraryPage.sources
        function onNotice(message) { notificationHost.present("music-source", message, false) }
    }
    Connections {
        target: playerViewModel
        function onImportFeedbackChanged() {
            if (playerViewModel.importFeedback.length > 0)
                notificationHost.present("queue", playerViewModel.importFeedback)
        }
        function onAudioOutputFeedbackChanged() {
            if (playerViewModel.audioOutputFeedback.length > 0)
                notificationHost.present(
                    "audio-output", playerViewModel.audioOutputFeedback)
        }
    }

    Connections {
        target: libraryViewModel
        function onFeedbackChanged() {
            if (libraryViewModel.feedback.length > 0)
                notificationHost.present("library", libraryViewModel.feedback)
        }
    }

    Connections {
        target: ecosystemViewModel
        function onFeedbackChanged() {
            if (ecosystemViewModel.feedback.length > 0)
                notificationHost.present(
                    "ecosystem", ecosystemViewModel.feedback, true)
        }
    }

    // Frameless windows retain native move/resize behavior through Qt's
    // platform window-system APIs. Handles are disabled while maximized.
    WindowResizeHandle {
        z: 100
        anchors.left: parent.left
        anchors.top: parent.top
        anchors.bottom: parent.bottom
        width: 6
        rootWindow: window
        edges: Qt.LeftEdge
    }
    WindowResizeHandle {
        z: 100
        anchors.right: parent.right
        anchors.top: parent.top
        anchors.bottom: parent.bottom
        width: 6
        rootWindow: window
        edges: Qt.RightEdge
    }
    WindowResizeHandle {
        z: 100
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.top: parent.top
        height: 6
        rootWindow: window
        edges: Qt.TopEdge
    }
    WindowResizeHandle {
        z: 100
        anchors.left: parent.left
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        height: 6
        rootWindow: window
        edges: Qt.BottomEdge
    }
    WindowResizeHandle {
        z: 101
        anchors.left: parent.left
        anchors.top: parent.top
        width: 10
        height: 10
        rootWindow: window
        edges: Qt.LeftEdge | Qt.TopEdge
    }
    WindowResizeHandle {
        z: 101
        anchors.right: parent.right
        anchors.top: parent.top
        width: 10
        height: 10
        rootWindow: window
        edges: Qt.RightEdge | Qt.TopEdge
    }
    WindowResizeHandle {
        z: 101
        anchors.left: parent.left
        anchors.bottom: parent.bottom
        width: 10
        height: 10
        rootWindow: window
        edges: Qt.LeftEdge | Qt.BottomEdge
    }
    WindowResizeHandle {
        z: 101
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        width: 10
        height: 10
        rootWindow: window
        edges: Qt.RightEdge | Qt.BottomEdge
    }

    onActiveChanged: {
        if (active)
            presentationViewModel.refreshReducedMotion()
    }

    StartupPreparation {
        id: preparation
        targetWindow: window
        requested: startup.waiting && !startup.previewing
        exposed: window.visible && window.visibility !== Window.Minimized
        // The local artwork already requested by the player can participate.
        // Login, metadata, online requests and beat analysis never gate entry.
        readonly property var artwork: requested && immersiveHome.beatSource
            ? immersiveHome.beatSource.artworkTexture : null
        readonly property bool coverReady: !artwork || artwork.status !== Image.Loading
            || !artwork.source.toString().startsWith("file:")
        assetsReady: coverReady
            && (!window.echo || echoScene.status === Loader.Error || (!!echoScene.core && echoScene.core.backgroundReady))
            && (!window.rave || raveScene.status === Loader.Error || (!!raveScene.core && raveScene.core.backgroundReady))
    }
    Loader {
        id: startup
        objectName: "startupLayer"
        anchors.fill: parent
        z: 160
        active: false
        focus: active
        readonly property StartupOpening opening: item as StartupOpening
        readonly property bool waiting: active && !!opening && !opening.entering
        readonly property bool parked: waiting && preparation.ready && !opening.autoEntry && opening.waiting
        property bool previewing: false
        property Item returnFocus: null
        onLoaded: item.forceActiveFocus()
        onActiveChanged: if (!active) {
            previewing = false
            returnFocus = null
        }
        sourceComponent: StartupOpening {
            automatic: window.appSettingsViewModel.environment.awakeningEntry !== "click"
            shaderReady: typeof qonicRecordOpeningReady !== "undefined" && qonicRecordOpeningReady
            progress: preparation.progress
            prepared: preparation.ready
            preview: startup.previewing
            exposed: window.visible && window.visibility !== Window.Minimized
            onEnteringChanged: if (entering) stage.wake()
            onFinished: {
                const previous = startup.returnFocus
                startup.active = false
                if (previous && previous.visible && previous.enabled) previous.forceActiveFocus()
                else stage.forceActiveFocus()
            }
        }
    }
    Connections {
        target: window.appSettingsViewModel
        function onStartupPreviewRequested() {
            if (startup.active || desktopViewModel.miniPlayer || window.appPresentationViewModel.reducedMotion)
                return
            startup.returnFocus = window.activeFocusItem
            startup.previewing = true
            startup.active = true
        }
    }
    Connections {
        target: window.appPresentationViewModel
        enabled: startup.active
        function onCurrentSurfaceChanged() { startup.active = false }
        function onReducedMotionChanged() {
            if (window.appPresentationViewModel.reducedMotion) startup.active = false
        }
    }
    Connections {
        target: desktopViewModel
        enabled: startup.active
        function onMiniPlayerChanged() {
            if (desktopViewModel.miniPlayer) startup.active = false
        }
    }
    Connections {
        target: window.appPlayerViewModel
        enabled: startup.active
        function onPlaybackStateChanged() {
            if (!startup.previewing && window.appPlayerViewModel.playbackState === "正在播放")
                startup.active = false
        }
    }
    Component.onCompleted: {
        desktopViewModel.attachWindow(window)
        desktopViewModel.restoreWindow(window)
        startup.active = appSettingsViewModel.environment.awakening === "on"
                         && !appPresentationViewModel.reducedMotion && !desktopViewModel.miniPlayer
                         && appPlayerViewModel.playbackState !== "正在播放"
        window.firstFramePending = startup.active && Qt.platform.pluginName === "windows"
        window.visible = true
    }

    onXChanged: desktopViewModel.trackNormalWindowGeometry(window)
    onYChanged: desktopViewModel.trackNormalWindowGeometry(window)
    onWidthChanged: desktopViewModel.trackNormalWindowGeometry(window)
    onHeightChanged: desktopViewModel.trackNormalWindowGeometry(window)
    // Taskbar restore can report Windowed after native minimization.
    onVisibilityChanged: {
        if (window.visibility === Window.Windowed && desktopViewModel.fullscreen)
            Qt.callLater(window.resumeFullscreen)
        desktopViewModel.trackNormalWindowGeometry(window)
        desktopViewModel.syncFullWindowSurface(window)
    }

    function resumeFullscreen() {
        if (visibility === Window.Windowed && desktopViewModel.fullscreen)
            window.showFullScreen()
    }

    readonly property bool startupActive: startup.active
    property bool orderExitApproved: false
    function confirmOrderExit() {
        if (desktopViewModel.miniPlayer)
            desktopViewModel.toggleMiniPlayer(window)
        desktopViewModel.activateWindow(window)
        orderExit.nextAction = null
        orderExit.failure = ""
        if (!orderExit.visible) orderExit.open()
    }

    onClosing: function(close) {
        closeBrandPopups()
        if (orderExitApproved) {
            orderExitApproved = false
            close.accepted = true
            return
        }
        close.accepted = !desktopViewModel.handleCloseRequest(window)
        if (close.accepted && orderExit.pending > 0) {
            close.accepted = false
            confirmOrderExit()
        }
    }

    Popup {
        id: orderExit
        objectName: "playlistExitPrompt"
        parent: Overlay.overlay
        anchors.centerIn: parent
        modal: true
        focus: true
        closePolicy: Popup.CloseOnEscape
        padding: 22
        width: 512
        readonly property int pending: Object.keys(window.appLibraryViewModel.playlistDrafts || ({})).length
        property string failure: ""
        property var nextAction: null
        property int playlistId: -1
        readonly property bool leaving: !!nextAction
        onClosed: {
            nextAction = null
            if (sceneSlot.consent) Qt.callLater(() => {
                if (sceneSlot.consent && !orderExit.visible) window.sceneHost.leaveScene()
            })
        }
        function finish(save) {
            if (leaving) {
                const library = window.appLibraryViewModel
                if (playlistId !== library.activePlaylistId) {
                    close()
                    return
                }
                if (library.playlistOrderDirty) {
                    if (save && !library.savePlaylistOrder()) {
                        failure = library.feedback
                        return
                    }
                    if (!save) library.discardPlaylistOrder()
                }
                const proceed = nextAction
                close()
                proceed()
                return
            }
            if (save) {
                failure = window.appLibraryViewModel.saveAllPlaylistOrders()
                if (failure) return
            } else {
                window.appLibraryViewModel.discardAllPlaylistOrders()
            }
            close()
            window.orderExitApproved = true
            window.close()
        }
        background: PopupSurface { paletteTheme: window.shellTheme; radius: 14 }
        contentItem: ColumnLayout {
            spacing: 16
            Label {
                text: orderExit.leaving ? "当前歌单的排序尚未保存" : "有 " + orderExit.pending + " 个歌单的排序尚未保存"
                color: window.shellTheme.primaryText
                font.pixelSize: 19
                font.bold: true
            }
            Label {
                Layout.fillWidth: true
                wrapMode: Text.Wrap
                maximumLineCount: 6
                elide: Text.ElideRight
                text: orderExit.failure || (orderExit.leaving ? "离开前是否保存《" + window.appLibraryViewModel.activePlaylistName + "》的歌曲顺序？" : "退出前是否保存这些歌单的歌曲顺序？")
                color: orderExit.failure ? window.shellTheme.error : window.shellTheme.secondaryText
            }
            RowLayout {
                Layout.fillWidth: true
                AppButton {
                    objectName: "cancelOrderExit"
                    theme: window.shellTheme
                    text: orderExit.leaving ? "取消" : "取消退出"
                    quiet: true
                    onClicked: orderExit.close()
                }
                Item { Layout.fillWidth: true }
                AppButton {
                    objectName: "discardOrderExit"
                    theme: window.shellTheme
                    implicitWidth: 146
                    text: orderExit.leaving ? "放弃并离开" : "放弃修改并退出"
                    onClicked: orderExit.finish(false)
                }
                AppButton {
                    objectName: "saveOrderExit"
                    theme: window.shellTheme
                    implicitWidth: 146
                    selected: true
                    text: orderExit.leaving ? "保存并离开" : "全部保存并退出"
                    onClicked: orderExit.finish(true)
                }
            }
        }
    }

    // Observe the start of an outside press without consuming the target control's click.
    PointHandler {
        parent: window.contentItem
        enabled: (globalSearch.activeFocus || window.musicTools) && !scopeMenu.visible
        acceptedButtons: Qt.LeftButton | Qt.RightButton | Qt.MiddleButton
        onActiveChanged: {
            if (!active) return
            if (window.musicTools && point.scenePosition.y > integratedHeader.height
                    && !(searchResults.visible && searchResults.hit(point.scenePosition))) {
                window.presentMusicTools(false)
                return
            }
            if (!globalSearch.activeFocus) return
            const pos = globalSearch.mapFromItem(parent, point.position.x, point.position.y)
            if (globalSearch.contains(pos)) return
            if (searchResults.visible && searchResults.hit(point.scenePosition)) return
            globalSearch.deselect()
            if (!window.musicTools)
                (window.borrowed ? sceneSlot : contentHost).forceActiveFocus(Qt.MouseFocusReason)
        }
    }

    StagePresentation {
        id: stage
        borrowed: window.borrowed
        availableStage: immersiveHome
        contentSettled: presentationViewModel.currentSurface === "home"
            && presentationViewModel.surfaceTransitionState !== "opening"
            && !shortcutInputGuard.popupFocused && !window.Overlay.overlay.visible
        prefs: window.appSettingsViewModel.environment
        library: window.appLibraryViewModel
        anchors.fill: parent
        z: 110
        host: window
        desktop: window.appDesktopViewModel
        navigation: window.appPresentationViewModel
        player: window.appPlayerViewModel
        theme: window.shellTheme
        guard: shortcutInputGuard
        barTop: playerBarHost.y
        headerBottom: integratedHeader.height
        onBrowseRequested: window.browse("player")
    }
    ShortcutInputGuard {
        id: shortcutInputGuard
        window: window
    }
    readonly property var keymap: appSettingsViewModel.shortcuts
    function shortcutHint(label, key) {
        const sequence = keymap.bindings[key]
        return sequence ? label + "  " + sequence : label
    }
    Connections {
        target: window.keymap.globalKeys
        function onActivated(key) {
            const binding = window.keymap.globalKeys.bindings[key]
            if (window.shortcutAllowed(key, binding, !window.active))
                window.activateShortcut(key)
        }
    }
    function shortcutAllowed(key, sequence, background = false) {
        if (borrowed && !desktopViewModel.miniPlayer
                && (sceneHost.sceneEditing || ["Left", "Right", "Up", "Down", "Return", "Enter", "/"].includes(sequence)
                    || ["find", "lock", "wake"].includes(key)
                    || (key === "globalSearch" && (!integrated || background)))) return false
        if (!sequence || (!background && (startup.active || shortcutInputGuard.popupFocused))) return false
        if (!background && (mainMenu.visible || aboutQonic.visible
                || (brandButton.activeFocus && ["Space", "Return", "Enter"].includes(sequence)))) return false
        const mini = desktopViewModel.miniPlayer
        const player = appPlayerViewModel
        // Text, IME candidates and editor navigation always have priority.
        if (!background && shortcutInputGuard.textInputFocused)
            return !mini && !stage.locked && ((key === "find" && sequence === "Ctrl+F")
                                              || (key === "globalSearch" && sequence === "Ctrl+K"))
        switch (key) {
        case "previous": return player.canGoPrevious
        case "next": return player.canGoNext
        case "playPause": case "stop": return player.hasTrack
        case "backward": case "forward": return player.canSeek && !player.isSeeking
        case "volumeDown": case "volumeUp": case "mute": case "mode": return true
        case "favorite": return player.hasTrack && appLibraryViewModel.currentTrackCanFavorite
        case "lock": return !mini && stage.immersive
        case "immersion": case "fullscreen": return !mini
        case "mini": return mini || !stage.locked
        case "lyrics": return player.hasTrack && !mini && !stage.locked
        default: return !mini && !stage.locked
        }
    }
    function activateShortcut(key) {
        const player = appPlayerViewModel
        const nav = appPresentationViewModel
        const home = nav.currentSurface === "home"
        switch (key) {
        case "playPause": player.togglePlayback(); break
        case "stop": player.stop(); break
        case "previous": player.previous(); break
        case "next": player.next(); break
        case "backward": case "forward": {
            const target = player.positionMs + (key === "forward" ? 5000 : -5000)
            player.beginSeek()
            player.commitSeek(Math.max(0, Math.min(player.durationMs, target)))
            break
        }
        case "volumeDown": case "volumeUp":
            player.volume = Math.min(1, Math.max(0, player.volume + (key === "volumeUp" ? .05 : -.05)))
            break
        case "mute": player.toggleMute(); break
        case "mode": player.cyclePlaybackMode(); break
        case "favorite": appLibraryViewModel.toggleFavorite(player.currentTrackId); break
        case "lyrics": home ? window.toggleLyricStage() : nav.togglePlaybackContext("lyrics"); break
        case "queue": home ? nav.openHomeContext("queue") : nav.toggleSessionQueue(); break
        case "library": window.changeSurface("library", () => nav.toggleSurface("library")); break
        case "globalSearch":
            stage.wake()
            if (integrated) window.presentMusicTools(true)
            else {
                globalSearch.forceActiveFocus()
                globalSearch.selectAll()
            }
            break
        case "find":
            if (searchResults.visible) searchResults.dismiss()
            Qt.callLater(window.focusSearch)
            break
        case "mini": desktopViewModel.toggleMiniPlayer(window); break
        case "fullscreen": desktopViewModel.toggleFullscreen(window); break
        case "immersion": sceneHost.leaveScene(); stage.locked ? stage.unlock() : stage.toggle(); break
        case "lock": stage.locked ? stage.unlock() : stage.lock(); break
        case "wake": stage.wake(); break
        }
    }
    Instantiator {
        model: window.keymap.actions
        delegate: Shortcut {
            required property var modelData
            readonly property string binding: window.keymap.bindings[modelData.key] || ""
            sequence: binding
            context: Qt.WindowShortcut
            enabled: window.shortcutAllowed(modelData.key, binding)
            autoRepeat: modelData.repeatable
            onActivated: window.activateShortcut(modelData.key)
        }
    }

    function focusSearch() {
        if (desktopViewModel.miniPlayer || shortcutInputGuard.popupFocused)
            return
        if (presentationViewModel.workspaceQueue) {
            immersiveHome.focusQueue()
        } else if (presentationViewModel.activeContext === "queue"
                   && (!presentationViewModel.leftPanel || !libraryPage.searchAvailable
                       || (presentationViewModel.preferredSide === "right" && !libraryPage.searchFocused)
                       || immersiveHome.queueSearchFocused)) {
            immersiveHome.focusQueue()
        } else if (libraryPage.enabled && libraryPage.focusSearch()) {
            return
        } else if (presentationViewModel.currentSurface === "home") {
            if (!presentationViewModel.leftPanel || presentationViewModel.navigationLocation !== "player")
                window.browse("player")
            libraryPage.focusSearch()
        }
    }

    // Only an unhandled Escape on the full-screen stage can arm or confirm exit.
    Timer {
        id: fullscreenExit
        interval: 3000
        readonly property bool eligible: window.active && desktopViewModel.fullscreen
            && !stage.suspended && !stage.locked && !stage.busy
            && !shortcutInputGuard.textInputFocused && !shortcutInputGuard.popupFocused
            && !searchResults.visible
        onEligibleChanged: if (!eligible) stop()
        function press() {
            if (!eligible) return
            if (!running) {
                start()
                return
            }
            stop()
            desktopViewModel.toggleFullscreen(window)
        }
    }

    PanelSurface {
        objectName: "fullscreenExitHint"
        overContent: true
        paletteTheme: window.shellTheme
        anchors.horizontalCenter: parent.horizontalCenter
        y: stage.topShown ? integratedHeader.height + 8 : 20
        z: 151
        enabled: false
        visible: fullscreenExit.running
        width: exitMessage.implicitWidth + 32
        height: 42
        radius: 16
        Behavior on y {
            enabled: fullscreenExit.running && !window.appPresentationViewModel.reducedMotion
            NumberAnimation { duration: 160; easing.type: Easing.OutCubic }
        }
        Row {
            id: exitMessage
            anchors.centerIn: parent
            spacing: 10
            Rectangle {
                width: 36
                height: 22
                radius: 6
                color: "#15ffffff"
                border.color: "#50ffffff"
                Text {
                    anchors.centerIn: parent
                    text: "Esc"
                    font.pixelSize: 13
                    font.weight: Font.DemiBold
                    color: theme.primaryText
                }
            }
            Text {
                anchors.verticalCenter: parent.verticalCenter
                text: "再按一次退出全屏"
                font.pixelSize: theme.typeBody
                color: theme.primaryText
            }
        }
    }

    Shortcut {
        sequence: "Escape"
        autoRepeat: false
        enabled: !startup.active && !desktopViewModel.miniPlayer && !shortcutInputGuard.popupFocused
        onActivated: {
            if (searchResults.visible)
                searchResults.dismiss()
            else if (window.musicTools)
                window.presentMusicTools(false)
            else if (window.borrowed || window.sceneHost.scenePending)
                window.sceneHost.escapeScene()
            else if (panelDismiss.topPanel && !globalSearch.activeFocus && !panelDismiss.popupOpen)
                window.dismissTopPanel()
            else if (shortcutInputGuard.textInputFocused)
                contentHost.forceActiveFocus()
            else if (stage.locked)
                stage.unlock()
            else if (stage.busy)
                window.goBack()
            else if (desktopViewModel.fullscreen)
                fullscreenExit.press()
            else
                stage.wake()
        }
    }

    Shortcut {
        sequence: "Toggle Media Play/Pause"
        context: Qt.ApplicationShortcut
        enabled: playerViewModel.hasTrack
        onActivated: playerViewModel.togglePlayback()
    }
    Shortcut {
        sequence: "Media Play"
        context: Qt.ApplicationShortcut
        enabled: playerViewModel.hasTrack
        onActivated: playerViewModel.play()
    }
    Shortcut {
        sequence: "Media Pause"
        context: Qt.ApplicationShortcut
        enabled: playerViewModel.hasTrack
        onActivated: playerViewModel.pause()
    }
    Shortcut {
        sequence: "Media Stop"
        context: Qt.ApplicationShortcut
        enabled: playerViewModel.hasTrack
        onActivated: playerViewModel.stop()
    }
    Shortcut {
        sequence: "Media Previous"
        context: Qt.ApplicationShortcut
        enabled: playerViewModel.canGoPrevious
        onActivated: playerViewModel.previous()
    }
    Shortcut {
        sequence: "Media Next"
        context: Qt.ApplicationShortcut
        enabled: playerViewModel.canGoNext
        onActivated: playerViewModel.next()
    }
}
