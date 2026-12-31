import QtQuick

// Material only; MusicCore retains its artwork, input and motion ownership.
Item {
    id: chrome
    objectName: "corePresetChrome"
    required property string preset
    required property color accentColor
    required property color surfaceColor
    readonly property bool pulse: preset === "pulse"
    readonly property bool flow: preset === "flow"

    Rectangle {
        anchors.fill: parent
        radius: width / 2
        gradient: Gradient {
            GradientStop {
                position: 0
                color: chrome.flow ? Qt.tint(chrome.surfaceColor, Qt.rgba(1, 1, 1, 0.17))
                                   : "#303944"
            }
            GradientStop { position: 0.46; color: chrome.flow ? chrome.surfaceColor : "#10151e" }
            GradientStop { position: 0.73; color: chrome.flow ? chrome.surfaceColor : "#242c36" }
            GradientStop { position: 1; color: "#0a0f16" }
        }
        border.width: Math.max(1, width * 0.009)
        border.color: Qt.tint(chrome.accentColor, Qt.rgba(1, 1, 1, 0.32))
    }
    Repeater {
        model: chrome.pulse ? 8 : 0
        delegate: Rectangle {
            required property int index
            anchors.centerIn: parent
            width: chrome.width * (0.60 + index * 0.045)
            height: width
            radius: width / 2
            color: "transparent"
            border.width: 1
            border.color: index % 2 === 0 ? "#24ffffff" : "#28000000"
        }
    }
    Rectangle {
        anchors.centerIn: parent
        width: parent.width * (chrome.flow ? 0.95 : 0.94)
        height: width
        radius: width / 2
        color: "transparent"
        border.width: Math.max(1, width * 0.007)
        border.color: Qt.rgba(chrome.accentColor.r, chrome.accentColor.g,
                              chrome.accentColor.b, chrome.flow ? 0.65 : 0.48)
    }
    Rectangle {
        visible: !chrome.flow
        anchors.centerIn: parent
        width: parent.width * (chrome.pulse ? 0.57 : 0.84)
        height: width
        radius: width / 2
        color: "transparent"
        border.width: Math.max(1, width * 0.007)
        border.color: "#68ffffff"
    }
}
