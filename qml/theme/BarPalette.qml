import QtQuick

// Ink is local to a glass bar. Menus, panels and the artwork keep their own palette.
QtObject {
    required property var theme
    required property bool light
    readonly property color primaryText: light ? "#171a1d" : "#fdfdfd"
    readonly property color secondaryText: light ? "#2e3030" : "#f0f2f5"
    readonly property color mutedText: light ? "#bd252a2c" : "#ddf4f6f8"
    readonly property color disabledText: light ? "#813c4142" : "#94e5eaf0"
    readonly property color accent: light ? theme.mixedColor("#071a17", theme.accent, .22) : theme.accent
    readonly property color well: light ? "#1b171815" : "#3305050d"
    readonly property color border: light ? "#44231e1c" : "#57ffffff"
    readonly property color hover: light ? "#170c151d" : "#25ffffff"
    readonly property color selected: light ? Qt.alpha(theme.accent, .58) : Qt.alpha(theme.accent, .19)

    function interaction(over: bool, down: bool, active: bool, danger: bool, quiet: bool): color {
        if (danger && (over || down)) return theme.interaction(over, down, active, true, quiet)
        if (active) return Qt.alpha(selected, selected.a + (down ? .14 : over ? .08 : 0))
        if (down) return Qt.alpha(hover, .22)
        if (over) return hover
        return quiet ? "transparent" : well
    }
}
