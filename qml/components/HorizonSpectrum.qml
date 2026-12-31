import QtQuick

// Horizontal stereo meter for the standalone spectrum composition.
Item {
    id: horizon
    required property var theme
    required property color accentColor
    property var fastSpectrum: []
    property var fastLeftSpectrum: []
    property var fastRightSpectrum: []
    property var slowSpectrum: []
    property var slowLeftSpectrum: []
    property var slowRightSpectrum: []
    property var meterSpectrum: []
    property var meterLeftSpectrum: []
    property var meterRightSpectrum: []
    property bool meterAvailable: false
    property int lifecycleGeneration: 0
    signal resetMeterPresentation()
    // Settle source/seek binding changes in one owned callback.
    Timer {
        id: resetSettlement
        interval: 0
        repeat: false
        onTriggered: horizon.resetMeterPresentation()
    }
    onLifecycleGenerationChanged: {
        resetMeterPresentation()
        resetSettlement.restart()
    }
    property bool analysisActive: false
    property bool reducedMotion: false
    property real contextFactor: 1.0
    readonly property int canonicalBandCount: theme.audioAnalysisV2SpectrumBandCount
    readonly property real inset: theme.horizonSpectrumEdgeInset
    readonly property int visualSegmentCount: theme.horizonSpectrumSegmentCount
    readonly property real segmentSpacing: 0.25
    readonly property real barFillRatio: 0.80
    readonly property real availableWidth: Math.max(0, width - inset * 2)
    readonly property real segmentSlotWidth: Math.max(
        1,
        (availableWidth - segmentSpacing * (visualSegmentCount - 1))
            / visualSegmentCount
    )
    readonly property real barWidth: Math.max(1, segmentSlotWidth * barFillRatio)
    readonly property real effectiveWaveformLeft: inset
    readonly property real effectiveWaveformRight: width - inset

    function bandPosition(index, half, last) {
        const left = index < half
        const step = left ? half - 1 - index : index - half
        return step / (half - 1) * last
    }

    function clamp01(value) {
        return Math.max(0, Math.min(1, Number(value) || 0))
    }

    function channelSpectrum(visualIndex, mixed, left, right) {
        const half = visualSegmentCount / 2
        if (visualIndex < half)
            return left.length > 0 ? left : mixed
        return right.length > 0 ? right : mixed
    }

    function interpolatedLevel(visualIndex, mixed, left, right) {
        const channel = channelSpectrum(visualIndex, mixed, left, right)
        if (!analysisActive || channel.length === 0)
            return 0
        const half = visualSegmentCount / 2
        const position = bandPosition(visualIndex, half, channel.length - 1)
        const lowerIndex = Math.floor(position)
        const upperIndex = Math.min(channel.length - 1, lowerIndex + 1)
        const fraction = position - lowerIndex
        return clamp01(
            clamp01(channel[lowerIndex]) * (1 - fraction)
                + clamp01(channel[upperIndex]) * fraction
        )
    }

    function slowLevelForIndex(visualIndex) {
        return interpolatedLevel(
            visualIndex, slowSpectrum, slowLeftSpectrum, slowRightSpectrum
        )
    }

    function fastLevelForIndex(visualIndex) {
        return interpolatedLevel(
            visualIndex, fastSpectrum, fastLeftSpectrum, fastRightSpectrum
        )
    }

    // Fixed-reference meter data is already mapped to 0..1. The legacy
    // fallback is explicit and does not pretend to be absolute dB.
    function bodyLevelForIndex(visualIndex) {
        if (meterAvailable)
            return interpolatedLevel(visualIndex, meterSpectrum, meterLeftSpectrum, meterRightSpectrum)
        return Math.pow(fastLevelForIndex(visualIndex), 2.0)
    }

    function visualExtensionForLevel(value) {
        return clamp01(value) * Math.max(0, height - 3)
    }

    Item {
        id: spectralRow
        anchors.fill: parent
        anchors.leftMargin: horizon.inset
        anchors.rightMargin: horizon.inset

        Repeater {
            model: horizon.visible && horizon.height > 3 ? horizon.visualSegmentCount : 0

            delegate: Item {
                id: bandSlot
                required property int index
                readonly property real targetBodyLevel:
                    horizon.bodyLevelForIndex(index)
                    * (horizon.reducedMotion ? horizon.theme.reducedMotionSpectrumFactor : 1)
                property bool initialized: false
                property real displayedBodyLevel: 0
                readonly property real bodyHeight:
                    horizon.visualExtensionForLevel(displayedBodyLevel)
                readonly property bool running: horizon.analysisActive && horizon.visible
                width: horizon.segmentSlotWidth
                x: index * (width + horizon.segmentSpacing)
                height: spectralRow.height
                opacity: horizon.analysisActive ? horizon.contextFactor * .88 : 0

                function resetPresentation() {
                    if (!initialized) return
                    bodyMotion.stop()
                    displayedBodyLevel = running ? targetBodyLevel : 0
                    marker.reset(displayedBodyLevel)
                }
                function retarget() {
                    if (!initialized) return
                    bodyMotion.stop()
                    if (!running || horizon.reducedMotion) {
                        resetPresentation()
                        return
                    }
                    bodyMotion.from = displayedBodyLevel
                    bodyMotion.to = targetBodyLevel
                    bodyMotion.duration = targetBodyLevel >= displayedBodyLevel ? 20 : 85
                    bodyMotion.start()
                    marker.follow(targetBodyLevel)
                }
                Component.onCompleted: {
                    initialized = true
                    resetPresentation()
                }
                onTargetBodyLevelChanged: retarget()
                onRunningChanged: resetPresentation()
                Connections {
                    target: horizon
                    function onResetMeterPresentation() { bandSlot.resetPresentation() }
                    function onReducedMotionChanged() { bandSlot.resetPresentation() }
                    function onMeterAvailableChanged() { bandSlot.resetPresentation() }
                }
                NumberAnimation {
                    id: bodyMotion
                    target: bandSlot
                    property: "displayedBodyLevel"
                    easing.type: Easing.Linear
                }
                Rectangle {
                    objectName: "horizonMeterBody" + bandSlot.index
                    anchors.horizontalCenter: parent.horizontalCenter
                    anchors.bottom: parent.bottom
                    width: horizon.barWidth
                    height: bandSlot.bodyHeight
                    color: horizon.accentColor
                    radius: Math.min(1, width / 2)
                    visible: height > 0.5
                }
                Item {
                    id: marker
                    anchors.fill: parent
                    property real peakLevel: 0
                    property real previousTargetLevel: 0
                    readonly property real capHeight: horizon.visualExtensionForLevel(
                        Math.max(peakLevel, bandSlot.displayedBodyLevel))
                    Component.onCompleted: reset(bandSlot.displayedBodyLevel)
                    function reset(level) {
                        peakMotion.stop()
                        peakLevel = previousTargetLevel = level
                    }
                    function follow(level) {
                        // Start the hold on a fall, including after a sustained plateau.
                        if (level >= peakLevel) {
                            peakMotion.stop()
                            peakLevel = level
                        } else if (previousTargetLevel >= peakLevel) {
                            peakMotion.stop()
                            peakLevel = Math.max(previousTargetLevel, bandSlot.displayedBodyLevel)
                            peakMotion.start()
                        }
                        previousTargetLevel = level
                    }
                    SequentialAnimation {
                        id: peakMotion
                        PauseAnimation { duration: 100 }
                        NumberAnimation {
                            target: marker
                            property: "peakLevel"
                            to: 0
                            duration: 600
                            easing.type: Easing.Linear
                        }
                    }
                    Rectangle {
                        objectName: "horizonMeterPeak" + bandSlot.index
                        anchors.horizontalCenter: parent.horizontalCenter
                        y: parent.height - marker.capHeight - height - 1
                        width: Math.max(1, parent.width * horizon.barFillRatio)
                        height: 1.5
                        color: Qt.rgba(horizon.accentColor.r * 0.55 + 0.45,
                                       horizon.accentColor.g * 0.55 + 0.45,
                                       horizon.accentColor.b * 0.55 + 0.45, 1)
                        opacity: 0.82
                        visible: !horizon.reducedMotion && marker.capHeight > 2
                    }
                }
            }
        }
    }
}
