import QtQuick

Item {
    id: backdrop
    required property var theme
    required property var libraryViewModel
    required property var presentationState
    required property var visualAnalysisState
    property var visualResponseProjection: null
    property bool sceneActive: false
    property color ambientTop: libraryViewModel.currentAmbientTopColor || "#1b1d22"
    property color ambientMiddle: libraryViewModel.currentAmbientMiddleColor || "#14161b"
    property color ambientBottom: libraryViewModel.currentAmbientBottomColor || "#0d1015"
    Behavior on ambientTop { ColorAnimation { duration: backdrop.presentationState.reducedMotion ? 0 : 420 } }
    Behavior on ambientMiddle { ColorAnimation { duration: backdrop.presentationState.reducedMotion ? 0 : 420 } }
    property real smoothedOverallLevel:
        sceneActive && visualResponseProjection
        ? visualResponseProjection.ambientEnergy
            * (presentationState.reducedMotion
               ? theme.ambientReducedMotionFactor : 1.0) : 0

    Behavior on smoothedOverallLevel {
        enabled: !!backdrop.visualResponseProjection && !backdrop.presentationState.reducedMotion
        NumberAnimation {
            duration: 260
            easing.type: Easing.OutCubic
        }
    }

    Rectangle {
        anchors.fill: parent
        color: backdrop.ambientMiddle
        gradient: Gradient {
            GradientStop {
                position: 0.0
                color: backdrop.ambientTop
            }
            GradientStop {
                position: 0.58
                color: backdrop.ambientMiddle
            }
            GradientStop { position: 1.0; color: backdrop.ambientBottom }
        }
    }

    Rectangle {
        anchors.fill: parent
        color: "transparent"
        border.width: 1
        border.color: "#18ffffff"
    }

    Rectangle {
        objectName: "ambientEnergyOverlay"
        anchors.fill: parent
        color: backdrop.libraryViewModel.currentArtworkAccentColor
        opacity: backdrop.smoothedOverallLevel * backdrop.theme.ambientOverlayOpacity
        visible: opacity > 0.001
    }
}
