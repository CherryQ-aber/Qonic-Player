import QtQuick

// Match the panel tint while keeping any underlying text out of the backdrop.
PanelSurface {
    objectName: "popupSurface"
    radius: paletteTheme.surfaceRadius
    overContent: true
}
