import QtQuick

Item {
    id: spectrumRoot
    required property var theme
    required property color accentColor
    property var fastSpectrum: []
    property var fastLeftSpectrum: []
    property var fastRightSpectrum: []
    property var slowSpectrum: []
    property var slowLeftSpectrum: []
    property var slowRightSpectrum: []
    property bool fixedReference: false
    property bool analysisActive: false
    property bool reducedMotion: false
    property real contextFactor: 1.0
    property real coreDiameter: 280
    readonly property int canonicalBandCount: theme.audioAnalysisV2SpectrumBandCount
    readonly property int visualSegmentCount: theme.orbitSpectrumSegmentCount
    property real attachedRadius: coreDiameter / 2
    property real maximumRadius: Math.min(width, height) / 2 - 2
    // Bars grow from the fixed support rim, not the moving disc.
    // Fit both body and detail inside the shared space budget.
    readonly property real orbitRadius: Math.max(0, attachedRadius - 0.5)
    readonly property real visualLengthScale: Math.max(0, Math.min(1,
        (maximumRadius - orbitRadius - 3) /
        (theme.orbitSpectrumBaseLength + theme.orbitSpectrumMaximumLength *
         (1 + theme.orbitSpectrumFastDetailLengthRatio) + 2)))

    function clamp01(value) {
        return Math.max(0, Math.min(1, Number(value) || 0))
    }

    function channelSpectrum(visualIndex, mixed, left, right) {
        const half = visualSegmentCount / 2
        if (visualIndex < half)
            return right.length > 0 ? right : mixed
        return left.length > 0 ? left : mixed
    }

    function channelPosition(visualIndex) {
        const half = visualSegmentCount / 2
        return visualIndex < half ? visualIndex : visualSegmentCount - 1 - visualIndex
    }

    function interpolatedLevel(visualIndex, mixed, left, right) {
        const channel = channelSpectrum(visualIndex, mixed, left, right)
        if (!analysisActive || channel.length === 0)
            return 0
        const half = visualSegmentCount / 2
        const position = channelPosition(visualIndex)
            * (channel.length - 1) / Math.max(1, half - 1)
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

    function visualMap(value) {
        if (fixedReference)
            return clamp01(value)
        const gained = clamp01(value * theme.orbitSpectrumVisualGain)
        const curved = Math.pow(gained, theme.orbitSpectrumVisualGamma)
        return clamp01(curved * (1 + theme.orbitSpectrumLocalContrast * (1 - curved)))
    }

    function bodyLevelForIndex(visualIndex) {
        return visualMap(fastLevelForIndex(visualIndex))
    }

    function trailLevelForIndex(visualIndex) {
        return visualMap(slowLevelForIndex(visualIndex))
            * theme.spectrumSlowBodyGain
    }

    function detailLevelForIndex(visualIndex) {
        return clamp01(Math.max(
            0, fastLevelForIndex(visualIndex) - slowLevelForIndex(visualIndex)
        ) * theme.spectrumFastDetailGain)
    }

    function visualExtensionForLevel(value) {
        return theme.orbitSpectrumBaseLength
            + clamp01(value) * theme.spectrumSlowBodyGain
                * theme.orbitSpectrumMaximumLength
    }

    Repeater {
        model: spectrumRoot.visible ? spectrumRoot.visualSegmentCount : 0

        delegate: Item {
            id: bandAnchor
            required property int index
            readonly property real targetBodyLevel:
                spectrumRoot.bodyLevelForIndex(index)
            readonly property real targetDetailLevel:
                spectrumRoot.detailLevelForIndex(index)
            readonly property real targetTrailLevel:
                spectrumRoot.trailLevelForIndex(index)
            property real displayedBodyLevel: targetBodyLevel
                * (spectrumRoot.reducedMotion
                   ? spectrumRoot.theme.reducedMotionSpectrumFactor : 1.0)
            property real displayedDetailLevel: targetDetailLevel
                * (spectrumRoot.reducedMotion
                   ? spectrumRoot.theme.reducedMotionSpectrumDetailFactor : 1.0)
            property real displayedTrailLevel: targetTrailLevel
                * (spectrumRoot.reducedMotion
                   ? spectrumRoot.theme.reducedMotionSpectrumFactor : 1.0)
            readonly property real bodyLength:
                (spectrumRoot.theme.orbitSpectrumBaseLength
                + displayedBodyLevel * spectrumRoot.theme.orbitSpectrumMaximumLength)
                * spectrumRoot.visualLengthScale
            readonly property real detailLength: displayedDetailLevel
                * spectrumRoot.theme.orbitSpectrumMaximumLength
                * spectrumRoot.theme.orbitSpectrumFastDetailLengthRatio
                * spectrumRoot.visualLengthScale
            readonly property real trailLength:
                (spectrumRoot.theme.orbitSpectrumBaseLength
                + displayedTrailLevel * spectrumRoot.theme.orbitSpectrumMaximumLength)
                * spectrumRoot.visualLengthScale
            anchors.fill: parent
            transformOrigin: Item.Center
            rotation: index * 360 / spectrumRoot.visualSegmentCount

            Rectangle {
                width: spectrumRoot.theme.orbitSpectrumBarWidth * 1.18
                height: bandAnchor.trailLength
                radius: width / 2
                anchors.horizontalCenter: parent.horizontalCenter
                y: parent.height / 2 - spectrumRoot.orbitRadius - height
                color: spectrumRoot.accentColor
                opacity: (0.025 + bandAnchor.displayedTrailLevel * 0.20)
                    * spectrumRoot.contextFactor
            }

            Rectangle {
                width: spectrumRoot.theme.orbitSpectrumBarWidth
                height: bandAnchor.bodyLength
                radius: width / 2
                anchors.horizontalCenter: parent.horizontalCenter
                y: parent.height / 2 - spectrumRoot.orbitRadius - height
                color: spectrumRoot.accentColor
                opacity: (spectrumRoot.analysisActive
                         ? 0.10 + bandAnchor.displayedBodyLevel * 0.62 : 0.035)
                         * spectrumRoot.contextFactor
            }

            Rectangle {
                width: Math.max(0.65, spectrumRoot.theme.orbitSpectrumBarWidth * 0.54)
                height: bandAnchor.detailLength
                visible: height > 0.1
                radius: width / 2
                anchors.horizontalCenter: parent.horizontalCenter
                y: parent.height / 2 - spectrumRoot.orbitRadius
                    - bandAnchor.bodyLength - height
                color: spectrumRoot.accentColor
                opacity: (0.035 + bandAnchor.displayedDetailLevel * 0.64)
                         * spectrumRoot.contextFactor
            }

            Behavior on displayedBodyLevel {
                enabled: !spectrumRoot.reducedMotion
                NumberAnimation { duration: spectrumRoot.theme.spectrumDisplayInterpolationDuration }
            }
            Behavior on displayedDetailLevel {
                enabled: !spectrumRoot.reducedMotion
                NumberAnimation { duration: spectrumRoot.theme.spectrumDisplayInterpolationDuration }
            }
            Behavior on displayedTrailLevel {
                enabled: !spectrumRoot.reducedMotion
                NumberAnimation { duration: spectrumRoot.theme.spectrumDisplayInterpolationDuration }
            }
        }
    }
}
