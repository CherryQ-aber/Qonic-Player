import QtQuick
import QtQuick.Controls

QtObject {
    id: guard
    required property var window

    // Media keys are independent. Ordinary shortcuts yield to editors and popups.
    readonly property var focused: guard.window ? guard.window.activeFocusItem : null
    readonly property bool popupFocused: {
        let item = focused
        while (item) {
            if (item === guard.window.Overlay.overlay)
                return true
            item = item.parent
        }
        return false
    }
    readonly property bool textInputFocused: {
        let item = focused
        while (item) {
            if (item instanceof TextInput || item instanceof TextEdit
                    || item instanceof ComboBox || item instanceof SpinBox)
                return true
            item = item.parent
        }
        return popupFocused
    }
}
