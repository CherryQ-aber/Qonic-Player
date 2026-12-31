import QtQuick
import QtQuick.Controls
import QtQuick.Layouts

// Only the confirmed RGB value leaves this popup. Dragging never writes settings.
Popup {
    id: editor
    objectName: "accentColorDialog"
    required property var theme
    required property color initialColor
    signal confirmed(string value)
    parent: Overlay.overlay
    anchors.centerIn: parent
    modal: true
    focus: true
    popupType: Popup.Item
    closePolicy: Popup.CloseOnEscape | Popup.CloseOnPressOutside
    width: 360
    padding: 20
    background: PopupSurface { paletteTheme: editor.theme }
    property real saturation: 0
    property real brightness: 1
    readonly property color sample: Qt.hsva(hue.value, saturation, brightness, 1)

    function loadColor(value: color) {
        if (value.hsvHue >= 0) hue.value = value.hsvHue
        saturation = value.hsvSaturation
        brightness = value.hsvValue
    }
    function setPoint(x: real, y: real) {
        saturation = Math.min(1, Math.max(0, x))
        brightness = Math.min(1, Math.max(0, y))
        code.text = sample.toString().toUpperCase()
    }
    function acceptColor() {
        if (!code.valid) return
        confirmed(code.normalized)
        close()
    }
    onAboutToShow: {
        hue.value = 0
        loadColor(initialColor)
        code.text = initialColor.toString().toUpperCase()
    }
    onOpened: plane.forceActiveFocus()

    contentItem: ColumnLayout {
        spacing: 14
        RowLayout {
            Layout.fillWidth: true
            Label {
                Layout.fillWidth: true
                text: "自定义强调色"
                font.pixelSize: 17
                font.weight: Font.DemiBold
                color: editor.theme.primaryText
            }
            Rectangle {
                implicitWidth: 50
                implicitHeight: 3
                radius: 1.5
                color: editor.sample
            }
            Rectangle {
                implicitHeight: 30
                implicitWidth: 30
                radius: 15
                color: editor.sample
                border.color: "#4dffffff"
                Glyph {
                    anchors.centerIn: parent
                    width: 15
                    kind: "play"
                    ink: editor.theme.interfaceStyle.buttonInk(editor.sample)
                }
            }
        }
        Rectangle {
            id: plane
            objectName: "accentColorPlane"
            Layout.fillWidth: true
            implicitHeight: 168
            activeFocusOnTab: true
            Accessible.name: "饱和度和亮度"
            Accessible.description: "左右方向键调整饱和度，上下方向键调整亮度。"
            radius: 8
            gradient: Gradient {
                orientation: Gradient.Horizontal
                GradientStop { position: 0; color: "white" }
                GradientStop { position: 1; color: Qt.hsva(hue.value, 1, 1, 1) }
            }
            Rectangle {
                anchors.fill: parent
                radius: parent.radius
                gradient: Gradient {
                    GradientStop { position: 0; color: "transparent" }
                    GradientStop { position: 1; color: "black" }
                }
            }
            Rectangle {
                width: 15
                height: width
                x: editor.saturation * plane.width - width / 2
                y: (1 - editor.brightness) * plane.height - height / 2
                radius: width / 2
                border.color: "#a0000000"
                color: "transparent"
                Rectangle {
                    anchors.fill: parent
                    anchors.margins: 1
                    radius: width / 2
                    border.width: 2
                    border.color: "white"
                    color: editor.sample
                }
            }
            MouseArea {
                anchors.fill: parent
                cursorShape: Qt.CrossCursor
                onPressed: mouse => {
                    plane.forceActiveFocus()
                    editor.setPoint(mouse.x / width, 1 - mouse.y / height)
                }
                onPositionChanged: mouse => {
                    if (pressed) editor.setPoint(mouse.x / width, 1 - mouse.y / height)
                }
            }
            Keys.onLeftPressed: editor.setPoint(editor.saturation - .01, editor.brightness)
            Keys.onRightPressed: editor.setPoint(editor.saturation + .01, editor.brightness)
            Keys.onUpPressed: editor.setPoint(editor.saturation, editor.brightness + .01)
            Keys.onDownPressed: editor.setPoint(editor.saturation, editor.brightness - .01)
        }
        Slider {
            id: hue
            objectName: "accentColorHue"
            Layout.fillWidth: true
            Accessible.name: "色相"
            implicitHeight: 20
            padding: 0
            stepSize: 1 / 360
            onMoved: code.text = editor.sample.toString().toUpperCase()
            background: Rectangle {
                height: 12
                width: hue.width
                y: (hue.height - height) / 2
                radius: 6
                gradient: Gradient {
                    orientation: Gradient.Horizontal
                    GradientStop { position: 0; color: "#ff0000" }
                    GradientStop { position: 1 / 6; color: "#ffff00" }
                    GradientStop { position: 2 / 6; color: "#00ff00" }
                    GradientStop { position: 3 / 6; color: "#00ffff" }
                    GradientStop { position: 4 / 6; color: "#0000ff" }
                    GradientStop { position: 5 / 6; color: "#ff00ff" }
                    GradientStop { position: 1; color: "#ff0000" }
                }
            }
            handle: Rectangle {
                width: 18
                height: 18
                x: hue.visualPosition * (hue.availableWidth - width)
                y: (hue.height - height) / 2
                radius: 9
                border.width: hue.visualFocus ? 4 : 2
                border.color: "white"
                color: Qt.hsva(hue.value, 1, 1, 1)
            }
        }
        RowLayout {
            Layout.fillWidth: true
            spacing: 10
            LibrarySearchField {
                id: code
                objectName: "accentColorHex"
                Layout.fillWidth: true
                theme: editor.theme
                showSearchIcon: false
                Accessible.name: "六位十六进制颜色"
                placeholderText: "#RRGGBB"
                readonly property string normalized: /^#?[0-9a-fA-F]{6}$/.test(text)
                    ? (text.startsWith("#") ? text : "#" + text).toLowerCase() : ""
                readonly property bool valid: normalized !== ""
                color: valid ? editor.theme.primaryText : editor.theme.error
                onNormalizedChanged: if (activeFocus && normalized.length) editor.loadColor(normalized)
                onAccepted: editor.acceptColor()
            }
            AppButton {
                objectName: "accentColorCancel"
                text: "取消"
                theme: editor.theme
                quiet: true
                Layout.preferredWidth: 64
                onClicked: editor.close()
            }
            AppButton {
                objectName: "accentColorConfirm"
                text: "确定"
                theme: editor.theme
                selected: true
                enabled: code.valid
                Layout.preferredWidth: 74
                onClicked: editor.acceptColor()
            }
        }
    }
}
