import QtQuick

// One shared projection for built-in controls. The preference lives in SettingsService, never
// in the GPU capability flag, the current song or an immersive preset.
QtObject {
    id: style
    required property var theme
    required property string requested
    property bool shadersReady: false
    property bool failed: false
    readonly property bool gpu: shadersReady && !failed
    readonly property bool soft: requested === "softGlass"
    readonly property int duration: theme.reduced ? 0 : 180
    readonly property int curve: Easing.InOutCubic
    property real amount: soft ? 1 : 0
    Behavior on amount {
        enabled: !style.theme.reduced
        NumberAnimation { duration: style.duration; easing.type: style.curve }
    }
    readonly property bool active: amount > 0

    function choose(classic: color, alternative: color): color {
        return !active ? classic : amount >= 1 ? alternative : theme.mixedColor(classic, alternative, amount)
    }
    function fade(classic: color): color {
        return active ? Qt.alpha(classic, classic.a * (1 - amount)) : classic
    }

    readonly property color hover: "#11f4f7ff"
    readonly property color pressed: "#2af4f7ff"
    readonly property color selection: theme.customAccent ? Qt.alpha(theme.accent, .16) : "#31549193"
    readonly property color control: "#19f9f5ff"
    readonly property color well: "#420c0b1c"
    readonly property color line: "#25f6f5ff"
    readonly property color focus: theme.customAccent ? theme.mixedColor(theme.accent, "#ffffff", .22) : "#a9f9e4"
    readonly property color menuTarget: theme.accent
    readonly property color light: "#fcf5ff"
    readonly property color shade: "#080719"
    readonly property real softness: 7.8
    readonly property real defaultFadeStart: .56
    readonly property color defaultNw: "#253954"
    readonly property color defaultNe: "#1f2946"
    readonly property color defaultSw: "#342547"
    readonly property color defaultSe: "#143741"
    readonly property color defaultGlow: "#214d54"
    readonly property int paletteMs: theme.reduced ? 0 : 420

    // Only host controls use this wash. Leave the stage artwork and its
    // existing Clear / Frosted / Solid preference in the rendering pipeline.
    readonly property bool onStage: !!theme.environment && theme.environment.visible
    readonly property bool lightStage: theme.echoInk || theme.raveOnStage
    function stageTint(strength: real): color {
        const alpha = lightStage ? Math.max(.82, strength) : strength
        return theme.mixedColor("#171825", Qt.alpha("#100d20", alpha), theme.glassMix)
    }
    // Original dark glass uses the old stage tint and keeps the background sharp.
    // Only the adaptive white bars need local diffusion and separate ink on the record.
    readonly property bool brightBackdrop: theme.backdropLuminance > .30
    readonly property bool adaptiveBars: !theme.sceneIntegrated && (theme.barTint === "adaptive"
                                          || (theme.barTint === "auto" && brightBackdrop))
    // Only fade between the two tints over graded artwork. Paper and ink
    // switch together on a fixed scene so they always retain contrast.
    property real whiteAmount: adaptiveBars ? 1 : 0
    Behavior on whiteAmount {
        enabled: style.active && style.theme.tintFollowsArtwork && style.theme.barTint === "auto"
                 && !style.theme.reduced && !style.theme.sceneIntegrated
        NumberAnimation { duration: 260; easing.type: Easing.InOutCubic }
    }
    function glassTint(dark: color, white: color): color {
        if (whiteAmount <= 0) return dark
        if (whiteAmount >= 1) return white
        return theme.mixedColor(dark, white, whiteAmount)
    }
    readonly property bool stageBars: onStage && adaptiveBars
    readonly property bool pale: stageBars && theme.paleBars
    readonly property bool paleLeft: pale && (theme.paleRecord || theme.glassMix < .5)
    readonly property BarPalette lightPalette: BarPalette { theme: style.theme; light: true }
    readonly property BarPalette darkPalette: BarPalette { theme: style.theme; light: false }
    readonly property var leftInk: !active || !stageBars ? theme : paleLeft ? lightPalette : darkPalette
    readonly property var headerInk: !active || !stageBars ? theme : pale ? lightPalette : darkPalette
    readonly property var dockInk: !active || !adaptiveBars ? theme : pale ? lightPalette : darkPalette
    function whiteTint(strength: real): color {
        if (!onStage) return Qt.alpha("#ffffff", strength)
        return theme.mixedColor(pale ? "#e6e6e6" : "#323338", Qt.alpha("#ffffff", strength), theme.glassMix)
    }
    readonly property var header: ({ radius: 21, spread: 7,
                                     fill: glassTint(stageTint(.38), whiteTint(pale ? .20 : .115)),
                                     shade: adaptiveBars ? "#1b1714" : style.shade,
                                     optics: adaptiveBars ? Qt.vector4d(3.45, .242, .095, .18)
                                                          : Qt.vector4d(3.8, .13, .065, .24) })
    readonly property var headerField: ({ radius: 11, spread: 3, fill: pale ? "#63ffffff" : "#2f000000",
                                          optics: field.optics })
    // A panel can span sand and dark vinyl. Give text a steadier base than
    // the shorter bars while retaining the background hue through the glass.
    readonly property var drawer: ({ radius: 24, spread: 10,
                                     fill: glassTint(stageTint(.63), whiteTint(pale ? .58 : .145)),
                                     optics: Qt.vector4d(4.4, .15, .12, .12) })
    readonly property var reader: ({ radius: 24, spread: 10,
                                     fill: glassTint(stageTint(.55), whiteTint(pale ? .61 : .16)),
                                     optics: Qt.vector4d(4.4, .13, .11, .09) })
    readonly property var compact: ({ radius: 17, spread: 6, fill: "#520e091e",
                                      optics: Qt.vector4d(3.2, .16, .055, .12) })

    // Radius, spread, fill. Optics = feather, top shine, shadow and lower fade.
    // The main list sits directly on the ambient field.
    readonly property var rail: ({ radius: 18, spread: 6, fill: "#280c0b1c",
                                   optics: Qt.vector4d(3.5, .105, .04, .34) })
    // The transport shares the same fill and contrast as the switches and tabs.
    readonly property color playLight: theme.accentFill
    function linearChannel(c: real): real {
        return c <= .04045 ? c / 12.92 : Math.pow((c + .055) / 1.055, 2.4)
    }
    function luminance(c: color): real {
        return .2126 * linearChannel(c.r) + .7152 * linearChannel(c.g) + .0722 * linearChannel(c.b)
    }
    function buttonInk(c: color): color {
        if (Qt.colorEqual(c, theme.mint)) return theme.mintInk
        return luminance(c) < .18 ? "#ffffff" : "#030304"
    }
    readonly property real playLuminance: luminance(playLight)
    readonly property bool darkButton: playLuminance < .18
    readonly property bool paleButton: playLuminance > .78
    readonly property color playInk: theme.accentInk
    readonly property color playHover: Qt.colorEqual(playLight, theme.mint) ? "#9bf6de"
                                      : theme.mixedColor(playLight, playLuminance > .8 ? "#121216" : "#ffffff", .12)
    readonly property color disc: "#d20d0919"
    readonly property color seekTrack: active && pale ? lightPalette.border : "#2bfff0ef"
    // The feathered base recedes before its geometric edge. Centre the
    // artwork and transport between the visible top and bottom instead.
    readonly property real dockCenter: (dock.topInset + theme.playerBarHeight) / 2 - 2
    readonly property color clockFill: "#fa14141e"
    readonly property int clockHeight: 28
    readonly property int clockGap: 14
    readonly property int compactClockHeight: 20
    readonly property int compactClockGap: 12
    readonly property var dock: ({ radius: 36, spread: 14, topInset: 10, fadeStart: .88,
                                   fill: glassTint(onStage ? stageTint(.52) : "#6b0f081b",
                                                   whiteTint(pale ? .24 : .14)),
                                   shade: adaptiveBars ? "#1b1714" : style.shade,
                                   cast: .125, glow: Qt.alpha(playLight, .18),
                                   optics: adaptiveBars ? Qt.vector4d(6.1, .285, .095, .44)
                                                        : Qt.vector4d(7, .18, .135, .55) })
    readonly property var field: ({ radius: 11, spread: 3, fill: "#4b0e0b1c",
                                    optics: Qt.vector4d(1.8, .105, .038, .06) })
    readonly property var lightOverlay: ({ radius: 14, spread: 10, fill: "#fbf3f4f4",
                                           optics: overlay.optics })
    readonly property var overlay: ({ radius: 14, spread: 10,
                                      fill: onStage && theme.effectiveMaterial === "solid" ? "#1c1b2a" : "#f41c1b2a",
                                      optics: Qt.vector4d(1.65, .18, .22, 0) })

    // Preserve hue while bounding both the darkest and brightest quadrants.
    // This is display grading of existing swatches, never image decoding.
    function grade(c: color): color {
        const luma = .213 * c.r + .715 * c.g + .072 * c.b
        const peak = Math.max(c.r, c.g, c.b)
        const scale = .264 / (.32 + luma + .10 * Math.max(0, peak - .5) + .20 * Math.max(0, luma - .5))
        return Qt.rgba(.058 + Math.max(0, 1.45*c.r - .45*luma) * scale,
                       .053 + Math.max(0, 1.45*c.g - .45*luma) * scale,
                       .094 + Math.max(0, 1.45*c.b - .45*luma) * scale, 1)
    }
}
