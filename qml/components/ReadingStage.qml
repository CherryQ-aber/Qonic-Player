pragma ComponentBehavior: Bound
import QtQuick
import Qt5Compat.GraphicalEffects
import "EchoStyle.js" as EchoStyle

Item {
    id: scene
    objectName: "readingStage"
    required property var theme
    required property bool bannerActive
    required property string mode
    required property var player
    required property var library
    required property bool reduced
    required property bool wide
    property bool useCurveText: false
    property string echoStyle: ""
    property bool rave: false
    property real raveTop: 0
    // Reserve the return control inside the clipped stage, including both 7 px gaps.
    readonly property real lyricBottom: rave ? 48 : height * .09
    readonly property bool echo: echoStyle !== ""
    readonly property color paperText: echo ? EchoStyle.get(echoStyle).words : "white"
    property real focusY: height / 2
    readonly property bool duet: mode === "panorama"
    readonly property bool compact: duet && !wide
    readonly property real wordsLeft: lyricViewport.x
    readonly property alias returnButton: browser.returnButton
    readonly property bool lyrics: mode === "lyrics" || mode === "panorama"
    readonly property bool meter: mode === "spectrum"
    // A single notification publishes owner, rows and timing together. Artwork
    // notifications must not recreate the lyric model during a track transition.
    readonly property var snapshot: library.lyricsSnapshot
    readonly property bool ready: lyrics && player.hasTrack && !!snapshot
                                  && !!snapshot.owner && snapshot.owner === player.currentTrackId
    readonly property var lines: ready ? snapshot.lines : []
    readonly property bool raveHeading: rave && lines.length > 0
    readonly property bool raveCard: rave && !lines.length
    readonly property bool timed: ready && lines.length > 0 && snapshot.synced
    property int seekGeneration: 0
    property int returnSeconds: 5
    property int lyricScale: 75
    readonly property int first: timed ? lines.findIndex(row => row.timestampMs >= 0) : -1
    readonly property int firstMs: first >= 0 ? lines[first].timestampMs : 0
    readonly property int current: {
        if (first < 0 || player.positionMs < firstMs)
            return -1
        let lo = first, hi = lines.length
        while (lo + 1 < hi) {
            const mid = (lo + hi) >> 1
            if (lines[mid].timestampMs <= player.positionMs)
                lo = mid
            else
                hi = mid
        }
        return lo
    }
    // Intro is a visual coordinate only. Never publish synthetic lyric times.
    property bool fromStart: false
    // The stage loader can unload while a composition transition is pending.
    // Keep the deferred alignment scoped to the lifetime of this instance.
    Timer {
        id: enterStage
        interval: 0
        onTriggered: {
            scene.fromStart = scene.ready && !scene.reduced && scene.player.positionMs <= 750
            words.resetPosition()
        }
    }
    readonly property bool atStart: player.positionMs <= 250
    onAtStartChanged: if (atStart) enterStage.restart()
    onSeekGenerationChanged: enterStage.restart()
    onReadyChanged: enterStage.restart()
    onSnapshotChanged: enterStage.restart()
    Component.onCompleted: enterStage.restart()
    // Cancel pending offscreen rows before the stage's QML context goes away.
    Component.onDestruction: words.model = null
    onReducedChanged: enterStage.restart()
    readonly property bool intro: fromStart && !reduced && first > 0 && firstMs >= 650 && current < 0
    readonly property real coordinate: {
        if (!intro)
            return current >= 0 ? current : first
        const t = Math.max(0, Math.min(1, player.positionMs / firstMs))
        return first * t*t*(3-2*t)
    }
    readonly property int visualIndex: Math.round(coordinate)
    readonly property int size: Math.max(18, Math.min(40, width / (wide ? 41 : 33), height / 15))
    // Use the available stage in logical pixels, including when a panel is open.
    // Only the metadata card without lyrics keeps the previous size limit.
    readonly property int baseLyricSize: {
        // A taller split view can afford more wrapping. Ease from about
        // 19 to 17 full-width glyphs per line as the stage grows.
        const room = Math.max(0, Math.min(1, (height - 540) / 420))
        const lineFit = width / (wide ? 46 - 4*room : 37)
        return Math.round(Math.max(17, Math.min(lineFit, height / 17.5)))
    }
    readonly property int lyricSize: Math.max(14, Math.round(baseLyricSize * lyricScale / 100))
    readonly property int cardSize: Math.min(35, baseLyricSize)
    clip: true

    component Caption: Text {
        property bool lyric: false
        // A translated line can briefly be detached when its delegate is recycled.
        width: parent?.width ?? 0
        // Keep scrolling text sharp during scale changes without building a
        // distance-field atlas for every new CJK glyph on the first frame.
        renderType: scene.useCurveText ? Text.CurveRendering : Text.QtRendering
        color: scene.paperText
        textFormat: Text.PlainText
        style: scene.echo && scene.echoStyle !== "deep" ? Text.Normal : Text.Raised
        styleColor: scene.rave && lyric ? "#50000000" : "#80000000"
        horizontalAlignment: scene.wide ? Text.AlignLeft : Text.AlignHCenter
        elide: Text.ElideRight
    }
    Column {
        id: metadata
        objectName: "stageMetadata"
        // Keep the same title and credits above synced lyrics or centred while waiting.
        visible: !scene.rave || scene.player.hasTrack
        opacity: !scene.rave && scene.bannerActive ? 0 : 1
        // Use the incoming opacity so a rapid track change can reverse the fade immediately.
        Behavior on opacity {
            id: metadataFade
            readonly property bool entering: targetValue === 1
            NumberAnimation {
                duration: scene.reduced ? 0 : (metadataFade.entering ? 900 : 260)
                easing.type: metadataFade.entering ? Easing.InOutSine : Easing.Linear
            }
        }
        width: scene.rave ? lyricViewport.width : scene.width * (scene.wide ? .405 : .8)
        x: scene.wide ? scene.width * .55 : (scene.width-width)/2
        readonly property bool centered: scene.wide && (!scene.player.hasTrack || (scene.ready && !scene.lines.length)
                                          || (scene.echo && !scene.ready))
        y: scene.raveHeading ? scene.raveTop
           : scene.raveCard ? scene.raveFocus - height/2
           : scene.compact ? Math.min(scene.height*.77, scene.height-height-6)
           : scene.meter ? scene.height*.81
           : centered ? (scene.height-height)/2
           : scene.duet ? Math.min(scene.height*.11, lyricViewport.y-height-6)
           : scene.lyrics ? scene.height*.06 : (scene.height-height)/2
        spacing: scene.raveHeading ? 3 : scene.raveCard ? Math.round(scene.cardSize*.35) : 7
        // Bound title fitting without feeding its implicit height back into the viewport.
        Item {
            width: parent.width
            height: heading.contentHeight
            HoverHandler { id: titleHover; enabled: (scene.rave || scene.duet) && heading.truncated }
            Caption {
                id: heading
                objectName: "stageTitle"
                text: scene.player.hasTrack ? scene.player.trackTitle : "Qonic"
                font.pixelSize: scene.raveCard ? Math.round(scene.cardSize * 1.12)
                                : scene.mode === "minimal" || metadata.centered
                                ? scene.size*1.32 : Math.min(26,scene.size)
                font.weight: Font.DemiBold
                height: scene.raveCard ? Math.min(lyricViewport.height*.62, scene.cardSize*3.25)
                        : !scene.duet ? undefined : metadata.centered ? scene.height*.30
                        : scene.compact ? scene.height*.26 - 58
                        : Math.min(scene.height*.16, lyricViewport.y - 48)
                wrapMode: scene.rave || scene.duet ? Text.Wrap : Text.NoWrap
                maximumLineCount: scene.raveHeading ? 2 : undefined
                fontSizeMode: scene.raveHeading ? Text.HorizontalFit
                              : scene.raveCard || scene.duet ? Text.Fit : Text.FixedSize
                minimumPixelSize: scene.raveHeading ? Math.min(21, font.pixelSize) : scene.raveCard ? 16 : 14
                QonicTip {
                    theme: scene.theme
                    requested: titleHover.hovered && heading.truncated
                    message: heading.text
                    parent: heading
                    maximumWidth: heading.width
                }
            }
        }
        Caption {
            id: credits
            objectName: "stageCredits"
            visible: !scene.rave || text.length > 0
            readonly property string fullText: {
                if (scene.compact && scene.current >= 0) return scene.lines[scene.current].text
                if (!scene.player.hasTrack) return "选择音乐开始播放"
                const parts = [scene.player.artist, scene.player.album]
                if (!scene.rave) return parts.filter(Boolean).join("   /   ")
                const names = parts.map(part => (part || "").trim())
                    .filter(part => part && !["未知艺术家","未知专辑","Unknown Artist","Unknown Album"].includes(part))
                const line = names.join("   /   ")
                return names.length === 2 && creditMetrics.advanceWidth(line) > width
                        ? names.join("\n") : line
            }
            font.pixelSize: scene.raveCard ? Math.max(15, Math.round(scene.cardSize*.66))
                            : scene.compact && scene.current >= 0 ? scene.lyricSize
                            : Math.min(18,scene.size*.71)
            FontMetrics { id: creditMetrics; font: credits.font }
            FontMetrics { id: smallest; font.family: credits.font.family; font.pixelSize: credits.minimumPixelSize }
            // Qt does not elide each explicit line separately. Keep both fields
            // readable and expose the unabridged pair on hover.
            text: scene.rave && fullText.includes("\n")
                  ? fullText.split("\n").map(line => smallest.elidedText(line, Qt.ElideRight, width)).join("\n")
                  : fullText
            readonly property bool shortened: scene.rave && (truncated || text !== fullText)
            wrapMode: scene.rave && !text.includes("\n") ? Text.Wrap : Text.NoWrap
            maximumLineCount: scene.rave ? 2 : undefined
            fontSizeMode: scene.rave ? Text.HorizontalFit : Text.FixedSize
            minimumPixelSize: 14
            opacity: scene.rave ? .8 : .76
            HoverHandler { id: creditHover; enabled: credits.shortened }
            QonicTip {
                theme: scene.theme
                requested: creditHover.hovered && credits.shortened
                message: credits.fullText
                maximumWidth: credits.width
            }
        }
        Caption {
            visible: scene.compact && scene.current >= 0 && text.length > 0
            text: scene.compact && scene.current >= 0
                  ? (scene.lines[scene.current].secondaryTexts || []).join("\n") : ""
            font.pixelSize: Math.max(11, Math.round(scene.lyricSize*.70))
            opacity: .76
        }
    }
    readonly property real raveFocus: lyricViewport.y + lyricViewport.height / 2
    Item {
        id: lyricViewport
        visible: scene.lyrics && !scene.compact
        x: scene.rave ? (scene.width-width)/2 : scene.width*(scene.wide ? .55 : .1)
        width: scene.rave ? Math.min(scene.width*.91, Math.max(495,scene.width*.52))
               // Keep the right margin for the swallowtail beside the book.
               : scene.width*(scene.echoStyle === "study" ? .325 : scene.wide ? .405 : .8)
        y: scene.rave ? scene.raveTop + (scene.raveHeading ? metadata.height + 7 : 0)
                      : scene.height*(scene.wide ? .25 : .21)
        height: Math.max(1, scene.height - y - scene.lyricBottom)
        Caption {
            anchors.verticalCenter: parent.verticalCenter
            visible: !scene.rave && scene.ready && !scene.lines.length && !scene.duet
            text: scene.player.hasTrack ? (scene.library.onlineResourceStatus || "暂无歌词") : ""
            font.pixelSize: 17
            opacity: .65
        }
        ListView {
            id: words
            objectName: "stageWords"
            anchors.fill: parent
            clip: true
            model: lyricViewport.visible ? scene.lines : []
            boundsBehavior: Flickable.StopAtBounds
            currentIndex: -1
            cacheBuffer: Math.ceil(height * 2)
            topMargin: scene.timed ? Math.max(0, scene.focusY - lyricViewport.y) : 0
            bottomMargin: scene.timed ? Math.max(0, height - topMargin) : 0
            onMovementStarted: browser.browsing = scene.timed
            layer.enabled: visible && count > 0 && GraphicsInfo.api !== GraphicsInfo.Software
            layer.effect: OpacityMask {
                maskSource: Rectangle {
                    width: words.width
                    height: words.height
                    gradient: Gradient {
                        GradientStop { position: 0; color: "transparent" }
                        GradientStop { position: .13; color: "white" }
                        GradientStop { position: .87; color: "white" }
                        GradientStop { position: 1; color: "transparent" }
                    }
                }
            }

            property int previous: -1
            NumberAnimation {
                id: moveRows
                target: words
                property: "contentY"
            }
            function resetPosition() {
                moveRows.stop()
                previous = -1
                Qt.callLater(alignRows)
            }
            function alignRows() {
                if (!count || height <= 0 || !visible || browser.suspended)
                    return
                if (!scene.timed) {
                    positionViewAtBeginning()
                    return
                }
                const index = Math.floor(scene.coordinate)
                if (index < 0 || index >= count)
                    return
                forceLayout()
                if (!itemAtIndex(index)) {
                    positionViewAtIndex(index, ListView.Center)
                    forceLayout()
                }
                const row = itemAtIndex(index)
                if (!row)
                    return
                const next = itemAtIndex(index + 1)
                let center = row.y + row.height/2
                if (next)
                    center += (scene.coordinate-index)*(next.y + next.height/2-center)
                const goal = center - (scene.focusY-lyricViewport.y)
                // Follow a window resize immediately, but keep animating lyric changes.
                const reflow = index === previous && !scene.intro && !moveRows.running
                moveRows.stop()
                if (reflow || scene.reduced || previous < 0 || Math.abs(index-previous) > 1)
                    contentY = goal
                else {
                    moveRows.to = goal
                    moveRows.duration = scene.intro ? 85 : 215
                    moveRows.easing.type = scene.intro ? Easing.Linear : Easing.OutCubic
                    moveRows.start()
                }
                previous = index
            }
            Connections {
                target: scene
                function onCoordinateChanged() { Qt.callLater(words.alignRows) }
                function onFocusYChanged() { words.resetPosition() }
                function onLyricSizeChanged() { words.resetPosition() }
            }
            onVisibleChanged: resetPosition()
            onModelChanged: resetPosition()
            onWidthChanged: resetPosition()
            onHeightChanged: resetPosition()
            delegate: Item {
                id: lyricRow
                objectName: "stageLyric-" + index
                required property int index
                required property var modelData
                width: words.width
                readonly property real rowPadding: Math.min(scene.lyricSize*.45, scene.height*.014)
                // Wrapping a preceding line can move the focused row without resizing it.
                onYChanged: if (focused) Qt.callLater(words.alignRows)
                onHeightChanged: if (focused) Qt.callLater(words.alignRows)
                height: lyricGroup.implicitHeight + 2*rowPadding
                readonly property bool validRow: scene.ready && index >= 0 && index < scene.lines.length
                readonly property bool focused: validRow && scene.timed && scene.visualIndex >= 0
                                                && index === scene.visualIndex
                readonly property int distance: Math.abs(index - scene.visualIndex)
                visible: validRow
                opacity: !validRow ? 0 : !scene.timed ? 1
                         : browser.suspended ? (focused ? 1 : .72)
                         : scene.visualIndex < 0 ? (index < 2 ? .25 : 0)
                         : focused ? 1 : scene.echo ? (distance === 1 ? .62 : distance === 2 ? .39 : distance === 3 ? .22 : 0)
                         : distance === 1 ? .45 : distance === 2 ? .18 : 0
                TapHandler {
                    enabled: lyricRow.visible && lyricRow.opacity > .05 && browser.canJump(lyricRow.modelData.timestampMs)
                    acceptedButtons: Qt.LeftButton
                    cursorShape: Qt.PointingHandCursor
                    onDoubleTapped: browser.jump(lyricRow.modelData.timestampMs)
                }
                Behavior on opacity {
                    enabled: lyricRow.validRow && scene.timed && scene.visualIndex >= 0
                    NumberAnimation { duration: scene.reduced ? 0 : 210 }
                }
                Column {
                    id: lyricGroup
                    width: parent.width
                    y: lyricRow.rowPadding
                    spacing: Math.max(3, Math.round(scene.lyricSize*.09))
                    // Scale around the group center without changing the delegate's
                    // layout height or wrapping on every lyric transition.
                    transformOrigin: scene.wide ? Item.Left : Item.Center
                    scale: !scene.timed || lyricRow.focused ? 1 : browser.suspended ? .86
                         : lyricRow.distance === 1 ? .82 : .72
                    Behavior on scale {
                        enabled: lyricRow.validRow && scene.timed && scene.visualIndex >= 0
                        NumberAnimation { duration: scene.reduced ? 0 : 210 }
                    }
                    Caption {
                        lyric: true
                        text: lyricRow.modelData.text
                        wrapMode: Text.Wrap
                        elide: Text.ElideNone
                        font.pixelSize: scene.lyricSize
                        font.weight: lyricRow.focused ? Font.DemiBold : Font.Normal
                    }
                    Repeater {
                        model: lyricRow.modelData.secondaryTexts || []
                        Caption {
                            required property string modelData
                            lyric: true
                            text: modelData
                            wrapMode: Text.Wrap
                            elide: Text.ElideNone
                            font.pixelSize: Math.max(11, Math.round(scene.lyricSize*.70))
                            opacity: .80
                        }
                    }
                }
            }
        }
        LyricBrowser {
            id: browser
            objectName: "stageLyricBrowser"
            anchors.fill: parent
            view: words
            theme: scene.theme
            player: scene.player
            timed: scene.timed
            owner: scene.ready ? scene.snapshot.owner : ""
            targetIndex: scene.visualIndex
            focusY: scene.focusY - lyricViewport.y
            reduced: scene.reduced
            returnSeconds: scene.returnSeconds
            seekGeneration: scene.seekGeneration
            buttonOffset: scene.lyricBottom - 7
            onSuspendedChanged: if (suspended) moveRows.stop()
            onResumed: words.resetPosition()
        }
    }
}
