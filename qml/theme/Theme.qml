import QtQuick

QtObject {
    id: palette
    property string interfaceAppearance: "softGlass"
    property string barTint: "auto"
    property bool tintFollowsArtwork: false
    property real backdropLuminance: paleBars ? 1 : 0
    property bool libraryShadersReady: false
    // Light drawer controls share the window's material, motion and GPU state.
    property bool lightPanel: false
    property QtObject interfaceStyle: InterfaceStyle {
        theme: palette
        requested: palette.interfaceAppearance
        shadersReady: palette.libraryShadersReady
    }
    // Classic always uses the stable workspace palette.
    property bool libraryMode: false
    property bool reduced: false
    property string requestedMaterial: "clear"
    readonly property string effectiveMaterial: requestedMaterial === "solid" ? "solid"
        : requestedMaterial === "frosted" && frostAvailable ? "frosted" : "clear"
    readonly property bool glass: interfaceStyle.active || effectiveMaterial !== "solid"
    property bool frostFailed: false
    property bool frostSupported: false
    property Item environment: null
    readonly property bool frostAvailable: frostSupported && !frostFailed
    readonly property bool frostActive: effectiveMaterial === "frosted" && !!environment && environment.visible
    property real glassMix: effectiveMaterial !== "solid" ? 1 : 0
    Behavior on glassMix { NumberAnimation { duration: reduced ? 0 : spatialMotionDuration; easing.type: Easing.InOutCubic } }
    readonly property color glassLight: libraryMode ? "#64798b"
                                         : environment && environment.visible && environment.illumination > 0
                                         ? environment.edgeTint
                                         : artworkPaletteSource && artworkPaletteSource.currentAmbientTopColor
                                         ? artworkPaletteSource.currentAmbientTopColor : "#1b1b1d"
    // One low-energy, top-lit wash. Keep the artwork hue out of text and focus.
    function lightWash(strength: real): color {
        return Qt.rgba(.45 + glassLight.r * .55, .45 + glassLight.g * .55,
                       .45 + glassLight.b * .55, strength)
    }
    function interaction(over: bool, down: bool, active: bool, danger: bool, quiet: bool): color {
        if (lightPanel) return interfaceStyle.lightPalette.interaction(over, down, active, danger, quiet)
        if (danger && (over || down))
            return Qt.rgba(.96, .15, .22, down ? .48 : .72)
        if (libraryMode || interfaceStyle.active) {
            if (active) return selectedRowFill(over, down, false)
            if (over || down) return down ? pressed : hover
        }
        if (!quiet && interfaceStyle.active) return interfaceStyle.choose("#3309111e", interfaceStyle.control)
        if (active)
            return Qt.rgba(accent.r, accent.g, accent.b, down ? .13 : over ? .29 : .20)
        if (down) return "#45040a13"
        if (over) return lightWash(.26)
        return quiet ? "transparent" : "#3309111e"
    }
    // Hover should brighten a selection, regardless of the current album hue.
    readonly property color librarySelection: customAccent ? mixedColor("#161f2a", accent, .20) : "#25433f"
    function selectedRowFill(over: bool, down: bool, translucent: bool): color {
        if (lightPanel) return interfaceStyle.lightPalette.interaction(over, down, true, false, false)
        const base = translucent && glass && !libraryMode && !interfaceStyle.active ? Qt.alpha(accent, .20)
                     : interfaceStyle.choose(librarySelection, interfaceStyle.selection)
        return down ? Qt.tint(base, "#17ffffff") : over ? Qt.tint(base, "#0effffff") : base
    }
    readonly property color well: lightPanel ? interfaceStyle.lightPalette.well : interfaceStyle.choose("#49050b15", interfaceStyle.well)
    readonly property int feedbackMs: reduced ? 0 : microMotionDuration
    readonly property color mint: "#70e6ca"
    // The brand and the scene keep their own colors. Fills use the exact user RGB.
    property color accentFill: mint
    readonly property bool customAccent: !Qt.colorEqual(accentFill, mint)
    readonly property color accentInk: interfaceStyle.buttonInk(accentFill)
    // Keep small icons and text readable against dark controls, even with a black fill.
    readonly property color accent: {
        if (lightPanel) return interfaceStyle.lightPalette.accent
        const c = accentFill
        const level = .213 * c.r + .715 * c.g + .072 * c.b
        return level >= .63 ? c : mixedColor(c, "#ffffff", (.63 - level) / (1 - level))
    }
    property bool sceneIntegrated: false
    property bool paleBars: false
    property bool paleRecord: false
    readonly property color likedHeart: "#ff4d61"
    readonly property color mintInk: "#092622"
    readonly property color panel: Qt.rgba(surface.r,surface.g,surface.b,0.965)
    readonly property color hairline: lightPanel ? "#30182126" : "#17ffffff"
    property bool raveOnStage: false
    property bool raveAvailable: false
    property bool raveFailed: false
    property bool echoAvailable: false
    property bool echoFailed: false
    property bool echoBeachAvailable: false
    property bool echoBeachFailed: false
    property bool echoWorldAvailable: false
    property bool echoWorldFailed: false
    property bool echoDeepAvailable: false
    property bool echoDeepFailed: false
    property bool echoStudyAvailable: false
    property bool echoStudyFailed: false
    property bool echoInk: false
    property bool nexusAvailable: false
    property bool nexusFailed: false
    property bool aetherAvailable: false
    property bool aetherFailed: false
    property bool environmentAvailable: false
    property var artworkPaletteSource: null
    property color artworkBackground: artworkPaletteSource
        ? artworkPaletteSource.currentArtworkBackgroundColor : "#15171b"
    property color artworkSurface: artworkPaletteSource
        ? artworkPaletteSource.currentArtworkSurfaceColor : "#22252b"
    property color artworkAccent: artworkPaletteSource
        ? artworkPaletteSource.currentArtworkAccentColor : "#78a9d4"
    property color artworkText: artworkPaletteSource
        ? artworkPaletteSource.currentArtworkTextColor : "#f1f3f5"

    function mixedColor(first: color, second: color, amount: real): color {
        const factor = Math.max(0, Math.min(1, amount))
        return Qt.rgba(
            first.r + (second.r - first.r) * factor,
            first.g + (second.g - first.g) * factor,
            first.b + (second.b - first.b) * factor,
            first.a + (second.a - first.a) * factor
        )
    }

    function paletteColor(base: color, swatch: color, amount: real): color {
        return libraryMode ? base : mixedColor(base, swatch, amount)
    }

    Behavior on artworkBackground { ColorAnimation { duration: reduced ? 0 : 420 } }
    Behavior on artworkSurface { ColorAnimation { duration: reduced ? 0 : 420 } }
    Behavior on artworkAccent { ColorAnimation { duration: reduced ? 0 : 420 } }
    Behavior on artworkText { ColorAnimation { duration: reduced ? 0 : 420 } }

    readonly property color background: libraryMode ? "#11161f" : mixedColor("#0c1019", artworkBackground, 0.24)
    readonly property color surface: lightPanel ? "#f2f4f5" : paletteColor("#19212e", artworkSurface, 0.16)
    readonly property color sidebar: libraryMode ? "#19212d" : mixedColor("#151c28", artworkBackground, 0.15)
    readonly property color input: lightPanel ? "#68ffffff" : interfaceStyle.choose(paletteColor("#242e3e", artworkSurface, 0.15), interfaceStyle.control)
    readonly property color border: lightPanel ? interfaceStyle.lightPalette.border : paletteColor("#3d444e", artworkAccent, 0.22)
    readonly property color separator: lightPanel ? hairline : interfaceStyle.choose(paletteColor("#30353d", artworkSurface, 0.32), interfaceStyle.line)
    readonly property color hover: lightPanel ? interfaceStyle.lightPalette.hover : interfaceStyle.choose(libraryMode ? "#0effffff" : mixedColor("#292f37", artworkSurface, 0.42), interfaceStyle.hover)
    readonly property color selected: lightPanel ? interfaceStyle.lightPalette.selected : interfaceStyle.choose(libraryMode || customAccent ? librarySelection : mixedColor("#1e363b", artworkAccent, 0.08), interfaceStyle.selection)
    readonly property color selectedHover: libraryMode || customAccent || interfaceStyle.active ? selectedRowFill(true, false, false) : mixedColor("#2e3c48", artworkAccent, 0.25)
    readonly property color pressed: lightPanel ? "#340c151d" : interfaceStyle.choose(libraryMode ? "#17ffffff" : mixedColor("#323f4b", artworkAccent, 0.18), interfaceStyle.pressed)
    readonly property color selectedPressed: libraryMode || customAccent || interfaceStyle.active ? selectedRowFill(false, true, false) : mixedColor("#374b59", artworkAccent, 0.30)
    readonly property color accentTint: paletteColor("#243746", artworkAccent, 0.30)
    readonly property color disabledSurface: lightPanel ? "#19182126" : paletteColor("#24282e", artworkSurface, 0.26)
    readonly property color artwork: lightPanel ? "#22131f2c" : paletteColor("#343a44", artworkSurface, 0.46)
    // Keep shared text ink stable. Changing every list label's colour can
    // switch subpixel glyph rendering on D3D even after a return to Classic.
    readonly property color mutedText: lightPanel ? interfaceStyle.lightPalette.mutedText : "#96a3b8"
    readonly property color disabledText: lightPanel ? interfaceStyle.lightPalette.disabledText : "#7d899d"
    readonly property color primaryText: lightPanel ? interfaceStyle.lightPalette.primaryText : paletteColor("#f1f3f5", artworkText, 0.28)
    readonly property color secondaryText: lightPanel ? interfaceStyle.lightPalette.secondaryText : paletteColor("#a9afb8", artworkText, 0.18)
    readonly property color reminderGold: "#f0cc88"
    readonly property color reminderBlue: "#79e1f4"
    readonly property color stageAccent: libraryMode ? mint : mixedColor(mint, artworkAccent, 0.12)
    readonly property color error: lightPanel ? "#8d212d" : "#ff9b9b"
    readonly property color errorSurface: lightPanel ? "#ffdedb" : "#442a2f"
    readonly property color dangerPressedSurface: "#623038"
    // Immersive contexts share these semantic neutrals. Artwork-derived
    // colors may accent them, but do not become a second palette authority.
    readonly property color immersivePrimaryText: primaryText
    readonly property color immersiveSecondaryText: secondaryText
    readonly property color immersiveContextSurface: "#241a2028"
    readonly property color immersiveContextBorder: border
    readonly property color immersiveSelectedSurface: "#283a48"
    readonly property color immersiveHoverSurface: hover
    readonly property color immersiveEmptyText: mutedText

    // Shared spacing scale. Components should combine these values instead of
    // inventing visually adjacent one-off margins.
    readonly property int spaceXs: 4
    readonly property int spaceSm: 8
    readonly property int spaceMd: 12
    readonly property int spaceLg: 16
    readonly property int spaceXl: 24
    readonly property int space2Xl: 32

    // Shared typography hierarchy for Library and reusable shell controls.
    readonly property int typeApplication: 20
    readonly property int typeSection: 22
    readonly property int typeBody: 14
    readonly property int typeControl: 13
    readonly property int typeMetadata: 12
    readonly property int typeCaption: 11

    // Global App Shell geometry. Library and Immersive Home consume the same shell;
    // only the content rendered inside the mode viewport may differ.
    readonly property int windowMargin: 24
    readonly property int majorSectionSpacing: 12
    readonly property int titleBarHeight: 64
    readonly property int headerHorizontalPadding: 12
    readonly property int headerGroupSpacing: 12
    readonly property int controlHeight: 36
    readonly property int surfaceNavigationButtonWidth: 86
    readonly property int floatingPlayerButtonWidth: 112
    readonly property int headerEndInset: 12
    readonly property int windowControlHitWidth: 44
    readonly property int windowControlVisualSize: 30
    readonly property int windowControlIconSize: 12
    readonly property int windowControlRadius: 8
    readonly property int controlRadius: 9
    readonly property int rowRadius: 10
    readonly property int inputRadius: 8
    readonly property int largeSurfaceRadius: 20
    readonly property int buttonRadius: controlRadius
    readonly property int surfaceRadius: 14
    readonly property int playerBarRadius: largeSurfaceRadius
    // Layout budgets in DIP, independent of the transport height.
    readonly property int browsePanelWidth: 400
    readonly property int sessionPanelWidth: 436
    readonly property int panelGap: 16
    readonly property int minimumStageWidth: 568
    readonly property int playerBarHeight: 96
    readonly property int radius: surfaceRadius

    // Scrollable content reserves this full interaction footprint so an
    // overlay-style vertical ScrollBar never covers meaningful content.
    readonly property int scrollBarGutter: 16
    readonly property int scrollBarGrooveWidth: 10
    readonly property int scrollBarHandleWidth: 6

    // Lightweight feedback is presented in a shell-owned overlay rather than
    // taking permanent space inside individual pages.
    readonly property int transientNotificationMaxWidth: 460
    readonly property int transientNotificationTimeout: 3200

    // Library information-density and responsive-column metrics.
    readonly property int librarySidebarMinWidth: 168
    readonly property int librarySidebarMaxWidth: 184
    readonly property real librarySidebarWidthRatio: 0.155
    readonly property int libraryNavigationHeight: 38
    readonly property int librarySidebarActionHeight: 32
    readonly property int libraryRegionSpacing: spaceMd
    readonly property int libraryContentInset: spaceXs
    readonly property int libraryTrackRowHeight: 46
    readonly property int libraryTrackNumberWidth: 32
    readonly property int libraryTrackStatusWidth: 64
    readonly property int libraryTrackStatusThreshold: 460
    readonly property int songRowActionWidth: 34
    readonly property int songRowActionSpacing: 3
    readonly property int libraryTrackArtworkSize: 36
    readonly property int libraryTrackMoreSize: 32
    readonly property int libraryTrackFavoriteSize: 16
    readonly property int libraryTrackGripSize: 28
    readonly property int libraryGroupRowHeight: 50
    readonly property int librarySearchWidth: 272
    readonly property int libraryAlbumColumnWidth: 220
    readonly property int libraryDurationColumnWidth: 56
    readonly property int libraryAlbumColumnThreshold: 720
    readonly property int libraryDurationColumnThreshold: 790
    readonly property int groupOpenActionWidth: 68
    readonly property int groupPlayActionWidth: 68
    readonly property int groupQueueActionWidth: 96
    readonly property int groupCountColumnWidth: 62
    readonly property int groupRemoveActionWidth: 94
    readonly property int contextMenuWidth: 248

    // Circular Music Core geometry. Diameter is derived from
    // the usable mode viewport and constrained by these shared safe bounds.
    readonly property int musicCoreMinDiameter: 236
    readonly property int musicCoreMaxDiameter: 420
    readonly property real musicCoreViewportWidthRatio: 0.42
    readonly property int musicCoreVerticalReserve: 88
    readonly property int musicCoreTopSafeInset: 62
    readonly property int musicCoreOpticalYOffset: 8
    readonly property int musicCoreOuterRingWidth: 8
    readonly property int musicCoreInnerRingWidth: 2
    readonly property int musicCoreArtworkInset: 16
    readonly property int musicCoreFocusRingWidth: 3
    readonly property real musicCoreHubRatio: 0.18
    readonly property int musicCoreHubMinDiameter: 42
    readonly property int musicCoreSpindleDiameter: 10
    readonly property int immersiveContextEntryDelay: 48

    // Music Core Motion v2. The Core only projects read-only Rhythm facts to
    // centered scale; it does not consume audio energy or visual event serials.
    readonly property int musicCorePreBeatWindowDuration: 58
    readonly property int musicCoreBeatSharpnessDuration: 14
    readonly property real musicCorePreCompressionScale: 0.995
    readonly property real musicCoreBeatImpactScale: 0.988
    readonly property int musicCoreBeatFallbackDuration: 8
    readonly property real musicCoreBeatRecoveryIntervalMultiplier: 1.5
    readonly property int musicCoreBeatRecoveryMinimumDuration: 300
    readonly property int musicCoreBeatRecoveryMaximumDuration: 700
    readonly property real beatPlayingPulseFloor: 0.16
    readonly property int beatAcquisitionInterval: 500
    readonly property int beatMinimumInterval: 333
    readonly property int beatMaximumInterval: 750
    readonly property int beatEvidenceMinimumSpacing: 135
    readonly property real beatEvidenceTransientThreshold: 0.42
    readonly property real beatEvidenceLowRiseThreshold: 0.065
    readonly property real beatIntervalSmoothing: 0.18
    readonly property real beatTempoHysteresis: 0.10
    readonly property real beatCandidateTolerance: 0.085
    readonly property int beatCandidateConfirmations: 3
    readonly property real beatPhaseCorrectionStrength: 0.16
    readonly property real beatPhaseCorrectionWindow: 0.24
    readonly property real beatConfidenceAcquireStep: 0.19
    readonly property real beatConfidenceStableFloor: 0.48
    readonly property int beatTransientBoostDuration: 360
    readonly property real beatTransientIntensityGain: 0.24
    readonly property int musicCoreDiscRotationDuration: 36000
    readonly property int musicCoreDiscAccelerationDuration: 720
    readonly property int primaryRippleCapacity: 8
    readonly property int primaryRippleCooldown: 260
    readonly property real primaryRippleBeatDurationRatio: 1.85
    readonly property int primaryRippleBeatDurationMinimum: 720
    readonly property int primaryRippleBeatDurationMaximum: 1320
    readonly property real primaryRippleMaximumRadiusRatio: 0.48
    readonly property int primaryRippleMaximumRadius: 430
    readonly property real primaryRippleInitialOpacity: 0.34
    readonly property real primaryRippleStrokeWidth: 2.1
    readonly property int lowFrequencyRippleCapacity: 6
    readonly property real lowFrequencyRippleTriggerThreshold: 0.30
    readonly property real lowFrequencyRippleRiseThreshold: 0.08
    readonly property int lowFrequencyRippleCooldown: 470
    readonly property int lowEmitterAttackDuration: 92
    readonly property int lowEmitterRecoveryDuration: 310
    readonly property real lowEmitterCompression: 0.045
    readonly property real lowEmitterFlashOpacity: 0.26
    readonly property real lowEmitterDiameterRatio: 0.48
    readonly property int lowEmitterMinimumDiameter: 304
    readonly property int lowFrequencyRippleDuration: 1780
    readonly property real lowFrequencyRippleMaximumRadiusRatio: 0.44
    readonly property int lowFrequencyRippleMaximumRadius: 470
    readonly property real lowFrequencyRippleInitialOpacity: 0.20
    readonly property real lowFrequencyRippleStrokeWidth: 2.8
    readonly property int highFrequencyRippleCapacity: 8
    readonly property real highFrequencyRippleTriggerThreshold: 0.22
    readonly property real highFrequencyRippleRiseThreshold: 0.055
    readonly property int highFrequencyRippleCooldown: 145
    readonly property int highEmitterAttackDuration: 46
    readonly property int highEmitterRecoveryDuration: 150
    readonly property real highEmitterCompression: 0.028
    readonly property real highEmitterFlashOpacity: 0.31
    readonly property real highEmitterDiameterRatio: 0.33
    readonly property int highEmitterMinimumDiameter: 210
    readonly property int highFrequencyRippleDuration: 860
    readonly property real highFrequencyRippleMaximumRadiusRatio: 0.38
    readonly property int highFrequencyRippleMaximumRadius: 390
    readonly property real highFrequencyRippleInitialOpacity: 0.15
    readonly property real highFrequencyRippleStrokeWidth: 1.15
    readonly property real lowFrequencyFieldXRatio: 0.18
    readonly property real lowFrequencyFieldYRatio: 0.21
    readonly property real highFrequencyFieldXRatio: 0.82
    readonly property real highFrequencyFieldYRatio: 0.76
    readonly property real lowFrequencyBandRatio: 0.28
    readonly property real highFrequencyBandRatio: 0.38
    readonly property real contextReactiveDimFactor: 0.34
    readonly property real reducedMotionReactiveFactor: 0.08
    // Audio Analysis v2 visual response tokens.  DSP range and dynamics stay in Python.
    readonly property int audioAnalysisV2SpectrumBandCount: 48
    readonly property real primaryRippleMinimumStrength: 0.18
    readonly property real lowEmitterBassWeight: 0.68
    readonly property real lowEmitterSubWeight: 0.32
    readonly property real lowEmitterTransientThreshold: 0.30
    readonly property real lowEmitterTransientRiseThreshold: 0.08
    readonly property real highEmitterEnergyGain: 0.82
    readonly property real highEmitterTransientThreshold: 0.22
    readonly property real highEmitterTransientRiseThreshold: 0.055
    readonly property real lowEmitterBodyCompression: 0.018
    readonly property real highEmitterBodyCompression: 0.010
    readonly property real lowEmitterBodyOpacityGain: 0.18
    readonly property real highEmitterBodyOpacityGain: 0.14
    readonly property real reducedMotionEmitterFactor: 0.18
    readonly property real spectrumSlowBodyGain: 0.92
    readonly property real spectrumFastDetailGain: 0.86
    readonly property int spectrumDisplayInterpolationDuration: 24
    readonly property real reducedMotionSpectrumFactor: 0.72
    readonly property real reducedMotionSpectrumDetailFactor: 0.28
    readonly property real ambientSlowEnergyGain: 0.72
    readonly property real ambientBassEnergyGain: 0.18
    readonly property real ambientHighEnergyGain: 0.10
    readonly property real ambientReducedMotionFactor: 0.50
    readonly property real ambientOverlayOpacity: 0.085
    readonly property int orbitSpectrumCanonicalBandCount: audioAnalysisV2SpectrumBandCount
    readonly property int orbitSpectrumSegmentCount: 160
    readonly property int orbitSpectrumGap: 16
    readonly property real orbitSpectrumBarWidth: 1.7
    readonly property real orbitSpectrumBaseLength: 0.35
    readonly property int orbitSpectrumMaximumLength: 48
    readonly property real orbitSpectrumFastDetailLengthRatio: 0.48
    readonly property real orbitSpectrumVisualGain: 1.45
    readonly property real orbitSpectrumVisualGamma: 0.76
    readonly property real orbitSpectrumLocalContrast: 0.82
    readonly property int orbitSpectrumAttackDuration: 34
    readonly property int orbitSpectrumReleaseDuration: 92
    // The standalone spectrum composition shares a fixed 96 columns per channel.
    readonly property int horizonSpectrumSegmentCount: 192
    readonly property int horizonSpectrumEdgeInset: 1
    readonly property real spectrumVisualGain: 1.72
    readonly property real spectrumVisualGamma: 0.56
    readonly property real ambientLevelStrength: 0.055
    readonly property real ambientLowEnergyStrength: 0.085
    readonly property real ambientHighEnergyStrength: 0.048
    readonly property int libraryRevealDistance: 38
    readonly property int secondarySurfaceRevealDistance: 22
    readonly property color transportDockSurface: "#19212e"
    readonly property real transportDockBorderOpacity: 0.095

    // Motion tokens are the single duration authority for QML transitions.
    readonly property int surfaceTransitionDuration: 240
    readonly property int spatialMotionDuration: 220
    readonly property int microMotionDuration: 120
}
