import QtQuick

// Mount the selected scene behind the opening only after its first frame.
// Keep the exact same instances for the handoff to the player.
Item {
    id: gate
    objectName: "startupPreparation"
    required property Window targetWindow
    required property bool requested
    required property bool exposed
    required property bool assetsReady
    property int phase: 0
    property bool submitted: false
    property bool timedOut: false
    readonly property bool preparing: requested && exposed
    readonly property bool mounted: preparing && (phase > 0 || timedOut)
    readonly property bool ready: phase === 6 || timedOut
    readonly property bool warming: mounted && !ready
    readonly property bool paintContent: mounted && (phase >= 2 || timedOut)
    readonly property bool paintHeader: mounted && (phase >= 3 || timedOut)
    readonly property bool paintTransport: mounted && (phase >= 4 || timedOut)
    readonly property real progress: ready ? 1 : phase / 6

    // Qt's asynchronous SVG reader primes the system font fallback lists
    // without shaping text on the GUI thread. Never hold entry for this.
    Image {
        objectName: "startupLyricFonts"
        visible: false
        asynchronous: true
        cache: false
        source: gate.phase === 6 && Qt.platform.pluginName === "windows" ? "lyric-fonts.svg" : ""
    }

    // Minimizing unloads the active scene. On restore the previous completion
    // no longer proves the new image instances are ready.
    onPreparingChanged: {
        phase = 0
        submitted = false
        timedOut = false
    }
    // A static software-rendered invitation may have stopped producing frames.
    // Request only the next handoff frame, never poll an outstanding image.
    function requestHandoffFrame() {
        if (preparing && !ready && phase > 0 && (phase < 4 || assetsReady))
            targetWindow.update()
    }
    onAssetsReadyChanged: requestHandoffFrame()
    onPhaseChanged: requestHandoffFrame()
    Connections {
        target: gate.preparing && !gate.ready ? gate.targetWindow : null
        // A burst of queued swap notifications cannot advance several phases
        // before the GUI thread has even prepared the next frame.
        function onAfterAnimating() { gate.submitted = true }
        function onFrameSwapped() {
            if (!gate.submitted || !gate.preparing || gate.ready) return
            gate.submitted = false
            // First the theme, then text, the header and playback controls.
            // Wait for the active images and a further presentation together.
            if (gate.phase >= 4 && !gate.assetsReady) gate.phase = 4
            else ++gate.phase
        }
    }
    Timer {
        running: gate.preparing && !gate.ready
        interval: 3200
        onTriggered: gate.timedOut = true
    }
}
