import QtQuick

Item {
    id: field
    required property var theme
    required property color accentColor
    property string fieldRole: "primary"
    property real originX: width / 2
    property real originY: height / 2
    property real baseDiameter: 280
    property real maximumRadius: 360
    property bool analysisActive: false
    property bool reducedMotion: false
    property real contextFactor: 1.0
    property int pulseSerial: 0
    property real pulseStrength: 0
    property real beatIntervalSeconds: 0
    property double lastRippleAt: 0
    property int nextRippleIndex: 0
    property int launchCount: 0
    property real lastLaunchedStrength: 0
    property real lastInitialRadius: 0
    readonly property real initialRadius: baseDiameter / 2
    readonly property int rippleCapacity: fieldRole === "primary"
        ? theme.primaryRippleCapacity
        : fieldRole === "low"
          ? theme.lowFrequencyRippleCapacity
          : theme.highFrequencyRippleCapacity
    readonly property int cooldown: fieldRole === "primary"
        ? theme.primaryRippleCooldown
        : fieldRole === "low"
          ? theme.lowFrequencyRippleCooldown
          : theme.highFrequencyRippleCooldown
    readonly property int rippleDuration: fieldRole === "primary"
        ? Math.round(Math.max(
              theme.primaryRippleBeatDurationMinimum,
              Math.min(
                  theme.primaryRippleBeatDurationMaximum,
                  beatIntervalSeconds * 1000
                      * theme.primaryRippleBeatDurationRatio
              )
          ))
        : fieldRole === "low"
          ? theme.lowFrequencyRippleDuration
          : theme.highFrequencyRippleDuration
    readonly property real initialOpacity: fieldRole === "primary"
        ? theme.primaryRippleInitialOpacity
        : fieldRole === "low"
          ? theme.lowFrequencyRippleInitialOpacity
          : theme.highFrequencyRippleInitialOpacity
    readonly property real strokeWidth: fieldRole === "primary"
        ? theme.primaryRippleStrokeWidth
        : fieldRole === "low"
          ? theme.lowFrequencyRippleStrokeWidth
          : theme.highFrequencyRippleStrokeWidth
    opacity: contextFactor

    function clamp01(value) {
        return Math.max(0, Math.min(1, Number(value) || 0))
    }

    function reset() {
        for (let index = 0; index < rippleCapacity; ++index) {
            const ripple = rippleRepeater.itemAt(index)
            if (ripple)
                ripple.settle()
        }
    }

    function emitRipple(strength, force) {
        const now = Date.now()
        if (!force && now - lastRippleAt < cooldown)
            return false
        const ripple = rippleRepeater.itemAt(nextRippleIndex)
        if (!ripple)
            return false
        const shapedStrength = clamp01(strength)
        ripple.launch(shapedStrength)
        nextRippleIndex = (nextRippleIndex + 1) % rippleCapacity
        lastRippleAt = now
        lastLaunchedStrength = shapedStrength
        lastInitialRadius = initialRadius
        ++launchCount
        return true
    }

    onPulseSerialChanged: {
        if (fieldRole === "primary" && analysisActive && !reducedMotion)
            emitRipple(Math.max(theme.primaryRippleMinimumStrength, pulseStrength), true)
    }

    onAnalysisActiveChanged: {
        if (!analysisActive)
            reset()
    }
    onReducedMotionChanged: {
        if (reducedMotion)
            reset()
    }

    Repeater {
        id: rippleRepeater
        model: field.rippleCapacity

        delegate: Rectangle {
            id: ripple
            required property int index
            property real launchedStrength: 0
            x: field.originX - width / 2
            y: field.originY - height / 2
            width: field.baseDiameter
            height: width
            radius: width / 2
            color: "transparent"
            border.width: field.strokeWidth * (0.78 + launchedStrength * 0.42)
            border.color: field.accentColor
            opacity: 0
            visible: opacity > 0.001
            transformOrigin: Item.Center

            function launch(strength) {
                launchedStrength = Math.max(0, Math.min(1, strength))
                rippleAnimation.restart()
            }

            function settle() {
                rippleAnimation.stop()
                scale = 1
                opacity = 0
            }

            ParallelAnimation {
                id: rippleAnimation
                NumberAnimation {
                    target: ripple
                    property: "scale"
                    from: 1.0
                    to: {
                        const strengthReach = 0.66 + ripple.launchedStrength * 0.34
                        return Math.max(
                            1.06,
                            field.maximumRadius * 2 / field.baseDiameter
                                * strengthReach
                        )
                    }
                    duration: field.rippleDuration
                        + Math.round(180 * ripple.launchedStrength)
                    easing.type: field.fieldRole === "low"
                        ? Easing.OutQuart : Easing.OutCubic
                }
                SequentialAnimation {
                    NumberAnimation {
                        target: ripple
                        property: "opacity"
                        from: 0
                        to: field.initialOpacity
                            * (0.58 + ripple.launchedStrength * 0.42)
                        duration: field.fieldRole === "high" ? 46 : 82
                    }
                    NumberAnimation {
                        target: ripple
                        property: "opacity"
                        to: 0
                        duration: field.rippleDuration
                            - (field.fieldRole === "high" ? 46 : 82)
                        easing.type: Easing.OutQuad
                    }
                }
            }
        }
    }
}
