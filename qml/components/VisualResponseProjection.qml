import QtQuick

Item {
    id: projection
    required property var theme
    required property var visualAnalysisState
    property bool playing: false
    property bool reducedMotion: false
    property real contextFactor: 1.0

    readonly property var analysisFrame: visualAnalysisState.analysisFrame || ({})
    readonly property var metadata: analysisFrame.metadata || ({})
    readonly property var capabilities: analysisFrame.capabilities || ({})
    readonly property var levels: analysisFrame.levels || ({})
    readonly property var energy: analysisFrame.energy || ({})
    readonly property var transients: analysisFrame.transients || ({})
    readonly property var spectrumDynamics: analysisFrame.spectrumDynamics || ({})
    readonly property var fastSpectrum: spectrumDynamics.fast || ({})
    readonly property var slowSpectrum: spectrumDynamics.slow || ({})
    readonly property var meterSpectrum: analysisFrame.meterSpectrum || ({})
    readonly property bool meterAvailable: spectrumAvailable
        && safeArray(meterSpectrum.mixed).length === 48
        && safeArray(meterSpectrum.left).length === 48
        && safeArray(meterSpectrum.right).length === 48
    readonly property var meterMixed: meterAvailable ? safeArray(meterSpectrum.mixed) : []
    readonly property var meterLeft: meterAvailable ? safeArray(meterSpectrum.left) : []
    readonly property var meterRight: meterAvailable ? safeArray(meterSpectrum.right) : []
    readonly property var meterSlowSpectrum: analysisFrame.meterSlowSpectrum || ({})
    readonly property bool meterDynamicsAvailable: meterAvailable
        && safeArray(meterSlowSpectrum.mixed).length === 48
        && safeArray(meterSlowSpectrum.left).length === 48
        && safeArray(meterSlowSpectrum.right).length === 48
    readonly property var meterSlowMixed: meterDynamicsAvailable ? safeArray(meterSlowSpectrum.mixed) : []
    readonly property var meterSlowLeft: meterDynamicsAvailable ? safeArray(meterSlowSpectrum.left) : []
    readonly property var meterSlowRight: meterDynamicsAvailable ? safeArray(meterSlowSpectrum.right) : []

    readonly property int analysisVersion: finiteNumber(metadata.analysisVersion, 0)
    readonly property int frameIndex: finiteNumber(metadata.frameIndex, 0)
    readonly property bool spectrumAvailable: playing
        && visualAnalysisState.analysisActive
        && analysisVersion === 2
        && capabilities.spectrum === true
        && capabilities.dynamics === true
        && spectrumDynamics.available === true
    readonly property bool semanticAvailable: playing
        && visualAnalysisState.analysisActive
        && analysisVersion === 2
        && capabilities.levels === true
        && capabilities.energy === true
        && levels.available === true
        && energy.available === true
    readonly property bool transientsAvailable: semanticAvailable
        && capabilities.transients === true
        && transients.available === true
    readonly property bool reactiveActive: spectrumAvailable && semanticAvailable
    readonly property bool transientEventsEnabled: transientsAvailable && frameIndex > 1

    readonly property var spectrumFastMixed: spectrumAvailable
        ? safeArray(fastSpectrum.mixed) : []
    readonly property var spectrumFastLeft: spectrumAvailable
        ? safeArray(fastSpectrum.left) : []
    readonly property var spectrumFastRight: spectrumAvailable
        ? safeArray(fastSpectrum.right) : []
    readonly property var spectrumSlowMixed: spectrumAvailable
        ? safeArray(slowSpectrum.mixed) : []
    readonly property var spectrumSlowLeft: spectrumAvailable
        ? safeArray(slowSpectrum.left) : []
    readonly property var spectrumSlowRight: spectrumAvailable
        ? safeArray(slowSpectrum.right) : []

    // Optional fourth-theme data, never used by the three meter presets.
    readonly property var osuLinearSpectrum: spectrumAvailable
        ? safeArray(analysisFrame.osuLinearSpectrum) : []
    readonly property var osuChannelPeaks: semanticAvailable
        ? safeArray(analysisFrame.osuChannelPeaks) : []
    readonly property real rmsLevel: semanticAvailable
        ? clamp01(levels.rms) : 0
    readonly property real slowLevel: semanticAvailable
        ? clamp01(levels.slow) : 0
    readonly property real subEnergy: semanticAvailable
        ? clamp01(energy.sub) : 0
    readonly property real bassEnergy: semanticAvailable
        ? clamp01(energy.bass) : 0
    readonly property real midEnergy: semanticAvailable
        ? clamp01(energy.mid) : 0
    readonly property real highEnergy: semanticAvailable
        ? clamp01(energy.high) : 0
    readonly property real lowTransient: transientsAvailable
        ? clamp01(transients.low) : 0
    readonly property real midTransient: transientsAvailable
        ? clamp01(transients.mid) : 0
    readonly property real highTransient: transientsAvailable
        ? clamp01(transients.high) : 0

    readonly property real lowEmitterBody: semanticAvailable ? clamp01(
        bassEnergy * theme.lowEmitterBassWeight
            + subEnergy * theme.lowEmitterSubWeight
    ) * contextFactor : 0
    readonly property real lowEmitterTrigger: transientEventsEnabled ? lowTransient : 0
    readonly property real highEmitterBody: semanticAvailable
        ? clamp01(highEnergy * theme.highEmitterEnergyGain) * contextFactor : 0
    readonly property real highEmitterTrigger: transientEventsEnabled ? highTransient : 0
    readonly property real ambientEnergy: semanticAvailable ? clamp01(
        slowLevel * theme.ambientSlowEnergyGain
            + bassEnergy * theme.ambientBassEnergyGain
            + highEnergy * theme.ambientHighEnergyGain
    ) * contextFactor : 0
    readonly property int lifecycleGeneration:
        finiteNumber(metadata.sourceGeneration, 0) * 1000000
            + finiteNumber(metadata.generation, 0)

    visible: false
    width: 0
    height: 0

    function finiteNumber(value, fallback) {
        const number = Number(value)
        return Number.isFinite(number) ? number : fallback
    }

    function clamp01(value) {
        return Math.max(0, Math.min(1, finiteNumber(value, 0)))
    }

    function safeArray(values) {
        return values && values.length !== undefined ? values : []
    }

}
