import QtQuick

Item {
    id: emitter
    required property var theme
    required property color accentColor
    property string emitterRole: "low"
    property real originX: width / 2
    property real originY: height / 2
    property real emitterDiameter: 180
    property real maximumRippleRadius: 430
    property bool analysisActive: false
    property bool reducedMotion: false
    property real contextFactor: 1.0
    property real bodyDrive: 0
    property real triggerStrength: 0
    property int lifecycleGeneration: 0
    property real previousTriggerStrength: 0
    property double lastResponseAt: 0
    property real pendingStrength: 0
    property real reactionProgress: 0
    property int responseSerial: 0
    property int releaseSerial: 0

    readonly property real bodyLevel: analysisActive
        ? clamp01(bodyDrive) * (reducedMotion
            ? theme.reducedMotionEmitterFactor : 1.0) : 0
    readonly property real emitterRadius: emitterDiameter / 2
    readonly property real visibleRimRadius: emitterRadius
    readonly property real triggerThreshold: emitterRole === "low"
        ? theme.lowEmitterTransientThreshold
        : theme.highEmitterTransientThreshold
    readonly property real riseThreshold: emitterRole === "low"
        ? theme.lowEmitterTransientRiseThreshold
        : theme.highEmitterTransientRiseThreshold
    readonly property int cooldown: emitterRole === "low"
        ? theme.lowFrequencyRippleCooldown
        : theme.highFrequencyRippleCooldown
    readonly property int attackDuration: emitterRole === "low"
        ? theme.lowEmitterAttackDuration
        : theme.highEmitterAttackDuration
    readonly property int recoveryDuration: emitterRole === "low"
        ? theme.lowEmitterRecoveryDuration
        : theme.highEmitterRecoveryDuration
    readonly property real compression: emitterRole === "low"
        ? theme.lowEmitterCompression
        : theme.highEmitterCompression
    readonly property real bodyCompression: emitterRole === "low"
        ? theme.lowEmitterBodyCompression
        : theme.highEmitterBodyCompression
    readonly property real bodyOpacityGain: emitterRole === "low"
        ? theme.lowEmitterBodyOpacityGain
        : theme.highEmitterBodyOpacityGain
    readonly property real flashOpacity: emitterRole === "low"
        ? theme.lowEmitterFlashOpacity
        : theme.highEmitterFlashOpacity
    opacity: contextFactor

    function clamp01(value) {
        return Math.max(0, Math.min(1, Number(value) || 0))
    }

    function triggerEmitter(strength) {
        const now = Date.now()
        if (!analysisActive || reducedMotion || now - lastResponseAt < cooldown)
            return false
        lastResponseAt = now
        pendingStrength = clamp01(strength)
        ++responseSerial
        impactAnimation.restart()
        return true
    }

    function releaseRipple() {
        if (!analysisActive || reducedMotion)
            return false
        ++releaseSerial
        return rippleField.emitRipple(pendingStrength, true)
    }

    function settle() {
        impactAnimation.stop()
        reactionProgress = 0
        pendingStrength = 0
        previousTriggerStrength = 0
        lastResponseAt = 0
        rippleField.reset()
    }

    // Resume at the current sample. A sustained peak from the hidden interval is not a new attack.
    onVisibleChanged: if (visible) previousTriggerStrength = clamp01(triggerStrength)
    onTriggerStrengthChanged: {
        if (!visible)
            return
        const current = clamp01(triggerStrength)
        const rising = current - previousTriggerStrength
        const thresholdCrossed = current >= triggerThreshold
            && previousTriggerStrength < triggerThreshold
        if (thresholdCrossed || rising >= riseThreshold)
            triggerEmitter(current)
        previousTriggerStrength = current
    }

    onAnalysisActiveChanged: {
        if (!analysisActive)
            settle()
    }
    onReducedMotionChanged: {
        if (reducedMotion)
            settle()
    }
    onLifecycleGenerationChanged: settle()

    Rectangle {
        id: emitterRim
        objectName: emitter.emitterRole === "low"
            ? "lowReactiveEmitter" : "highReactiveEmitter"
        x: emitter.originX - width / 2
        y: emitter.originY - height / 2
        width: emitter.emitterDiameter
        height: width
        radius: width / 2
        color: Qt.rgba(
            emitter.accentColor.r,
            emitter.accentColor.g,
            emitter.accentColor.b,
            (emitter.emitterRole === "low" ? 0.055 : 0.038)
                + emitter.bodyLevel * emitter.bodyOpacityGain
        )
        border.width: emitter.emitterRole === "low" ? 2.0 : 1.1
        border.color: emitter.accentColor
        opacity: (emitter.emitterRole === "low" ? 0.20 : 0.16)
            + emitter.bodyLevel * emitter.bodyOpacityGain
            + emitter.reactionProgress * emitter.flashOpacity
        scale: 1 - emitter.bodyLevel * emitter.bodyCompression
            - emitter.reactionProgress * emitter.compression
        transformOrigin: Item.Center
    }

    CoreRippleField {
        id: rippleField
        objectName: emitter.emitterRole === "low"
            ? "lowFrequencyRippleField" : "highFrequencyRippleField"
        anchors.fill: parent
        fieldRole: emitter.emitterRole
        originX: emitter.originX
        originY: emitter.originY
        baseDiameter: emitter.visibleRimRadius * 2
        maximumRadius: emitter.maximumRippleRadius
        analysisActive: emitter.analysisActive
        reducedMotion: emitter.reducedMotion
        contextFactor: 1.0
        accentColor: emitter.accentColor
        theme: emitter.theme
    }

    SequentialAnimation {
        id: impactAnimation
        NumberAnimation {
            target: emitter
            property: "reactionProgress"
            from: 0
            to: 1
            duration: emitter.attackDuration
            easing.type: Easing.OutCubic
        }
        ScriptAction { script: emitter.releaseRipple() }
        NumberAnimation {
            target: emitter
            property: "reactionProgress"
            to: 0
            duration: emitter.recoveryDuration
            easing.type: emitter.emitterRole === "low"
                ? Easing.OutQuart : Easing.OutCubic
        }
    }
}
