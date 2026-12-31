import QtQuick
import QtQuick.Shapes

// Original 24-unit line set. Filled glyphs are reserved for media actions.
Item {
    id: mark
    required property string kind
    required property color ink
    implicitWidth: 18
    implicitHeight: implicitWidth
    readonly property bool solid: ["play", "pause", "previous", "next", "more", "favoriteFilled"].includes(kind)
    function drawing(k) {
        switch (k) {
        case "refresh": return "M20 9A8.5 8.5 0 1 0 20 15M20 4V9H15"
        case "rename": return "M14 5L19 10M4 20L9 19L21 7L16 2L4 14Z M13 21H21"
        case "batch": return "M3 5H16M3 11H12M3 17H8M12 16L15 19L21 12"
        case "left": return "M15 5L8 12L15 19"
        case "right": return "M9 5L16 12L9 19"
        case "keyboard": return "M2 5H22V19H2ZM6 9H6.3M10 9H10.3M14 9H14.3M18 9H18.3M6 12H6.3M10 12H10.3M14 12H14.3M18 12H18.3M8 15.3H16"
        case "shield": return "M12 2L21 5V11Q21 18 12 22Q3 18 3 11V5ZM8 12L11 15L16.5 9"
        case "shieldAlert": return "M12 2L21 5V11Q21 18 12 22Q3 18 3 11V5ZM12 7V12M12 16V16.2"
        case "copies": return "M8 8H21V21H8ZM4 16H3V3H16V4"
        case "changed": return "M4 11A8 8 0 1 1 5 16M4 5V11H10M12 8V13L15 15"
        case "missing": return "M4 3H15L20 8V21H4ZM8 10L16 18M8 18L16 10"
        case "warning": return "M12 3L22 21H2ZM12 9V14M12 17V18"
        case "grid": return "M3 3H10V10H3ZM14 3H21V10H14ZM3 14H10V21H3ZM14 14H21V21H14Z"
        case "list": return "M3 5H5M9 5H21M3 12H5M9 12H21M3 19H5M9 19H21"
        case "trash": return "M4 6H20M9 6V3H15V6M6 6L7 21H17L18 6M10 10V17M14 10V17"
        case "plus": return "M4 12H20M12 4V20"
        case "brand": return "M19 15A9 9 0 1 0 15 20 M9 13L12 10L21 21 M5 12L9 8"
        case "extensions": return "M3 3H10V10H3ZM3 14H10V21H3ZM14 14H21V21H14ZM14 6.5H21M17.5 3V10"
        case "star": return "M12 2.5L15 8.6L21.8 9.6L16.9 14.4L18.1 21.1L12 17.9L5.9 21.1L7.1 14.4L2.2 9.6L9 8.6Z"
        case "info": return "M21 12A9 9 0 1 1 3 12A9 9 0 1 1 21 12M12 7.5V7.8M10.8 11.2H12V16.5M10.5 16.5H13.5"
        case "search": return "M17 10.5A6.5 6.5 0 1 1 4 10.5A6.5 6.5 0 1 1 17 10.5M15.5 15.5L21 21"
        case "library": return "M4 4V20M9 4V20M14 6L20 20"
        case "player": return "M10 17V6L20 4V15M10 17A3 3 0 1 1 4 17A3 3 0 1 1 10 17M20 15A3 3 0 1 1 14 15A3 3 0 1 1 20 15"
        case "queueAdd": return "M3 5H5M9 5H20M3 12H5M9 12H12M3 19H5M9 19H12M18 12V20M14 16H22"
        case "libraryRemove": return "M4 4V20M9 4V20M14 5L17 12M14 18H22"
        case "remove": return "M21 12A9 9 0 1 1 3 12A9 9 0 1 1 21 12M8 12H16"
        case "moveUp": return "M12 20V5M5 12L12 5L19 12"
        case "moveDown": return "M12 4V19M5 12L12 19L19 12"
        case "lyrics": return "M5 3H19Q21 3 21 5V16Q21 18 19 18H11L6 21V18H5Q3 18 3 16V5Q3 3 5 3ZM7 8H17M7 13H14"
        case "cover": return "M5 3H19Q21 3 21 5V19Q21 21 19 21H5Q3 21 3 19V5Q3 3 5 3ZM3 17L9 11L14 16L17 13L21 17M17 8A1.5 1.5 0 1 1 14 8A1.5 1.5 0 1 1 17 8"
        case "playlistAdd": return "M3 5H19M3 10H13M3 15H9M16.5 12V21M12 16.5H21"
        case "playlists": return "M3 5H19M3 10H13M3 15H10M17 17V10L21 9M17 17A3 3 0 1 1 11 17A3 3 0 1 1 17 17"
        case "visual": return "M3 11V14M7.5 6V18M12 3V21M16.5 8V16M21 10V14"
        case "settings": return "M3 7H7M12 7H21M3 17H12M17 17H21M12 7A2.5 2.5 0 1 1 7 7A2.5 2.5 0 1 1 12 7M17 17A2.5 2.5 0 1 1 12 17A2.5 2.5 0 1 1 17 17"
        case "window": return "M5 4H19Q21 4 21 6V18Q21 20 19 20H5Q3 20 3 18V6Q3 4 5 4ZM3 9H21"
        case "mini": return "M9 19H5Q3 19 3 17V6Q3 4 5 4H19Q21 4 21 6V9M12 12H21V20H12Z"
        case "immersion": return "M6 3H4Q3 3 3 4V7M18 3H20Q21 3 21 4V7M3 17V20Q3 21 4 21H6M18 21H20Q21 21 21 20V17M17 12A5 5 0 1 1 7 12A5 5 0 1 1 17 12Z"
        case "unlocked": case "locked":
            return "M7 10H17Q19 10 19 12V19Q19 21 17 21H7Q5 21 5 19V12Q5 10 7 10ZM12 14V17M8 10V7A4 4 0 0 1 16 7"
                + (k === "locked" ? "V10" : "")
        case "fullscreen": return "M3 9V3H9M15 3H21V9M21 15V21H15M9 21H3V15"
        case "exitFullscreen": return "M3 9H9V3M15 3V9H21M21 15H15V21M9 21V15H3"
        case "expand": return "M5 10V5H10M14 5H19V10M19 14V19H14M10 19H5V14"
        case "home": return "M3 10L12 2.8L21 10V19Q21 21 19 21H15V14H9V21H5Q3 21 3 19Z"
        case "back": return "M19 12H5M12 5L5 12L12 19"
        case "close": return "M6 6L18 18M6 18L18 6"
        case "check": return "M4 12L10 18L20 6"
        case "down": return "M6 9L12 15L18 9"
        case "folders": return "M3 7Q3 5 5 5H10L13 8H19Q21 8 21 10V17Q21 19 19 19H5Q3 19 3 17ZM4 10H20"
        case "locate": return "M12 2V6M12 18V22M2 12H6M18 12H22M19 12A7 7 0 1 1 5 12A7 7 0 1 1 19 12M14 12A2 2 0 1 1 10 12A2 2 0 1 1 14 12"
        case "favoriteFilled":
        case "favorites": return "M12 20.4C10.4 19.3 3 14.3 3 8.9C3 4.1 8.8 2.8 12 6.9C15.2 2.8 21 4.1 21 8.9C21 14.3 13.6 19.3 12 20.4Z"
        case "artists": return "M16 8A4 4 0 1 1 8 8A4 4 0 1 1 16 8M4 20C5 12 19 12 20 20"
        case "albums": return "M21 12A9 9 0 1 1 3 12A9 9 0 1 1 21 12M14 12A2 2 0 1 1 10 12A2 2 0 1 1 14 12M6.5 12Q7 8 11 6.5"
        case "recent": return "M3 10A9 9 0 1 1 4 16M3 5V10H8M12 7V12L15 14"
        case "more": return "M3 10.5H6V13.5H3ZM10.5 10.5H13.5V13.5H10.5ZM18 10.5H21V13.5H18Z"
        case "drag": return "M5 8H19M5 12H19M5 16H19"
        case "audio": return "M3 15V12A9 9 0 1 1 21 12V15M3 13H7V20H5Q3 20 3 18ZM21 13H17V20H19Q21 20 21 18Z"
        case "previous": return "M5 5H8V19H5ZM19 5L8 12L19 19Z"
        case "next": return "M16 5H19V19H16ZM5 5L16 12L5 19Z"
        case "play": return "M6 4Q6 2 8 3L21 11Q22.5 12 21 13L8 21Q6 22 6 20Z"
        case "pause": return "M5 4H10V20H5ZM14 4H19V20H14Z"
        case "queue": return "M4 6H5M9 6H20M4 12H5M9 12H20M4 18H5M9 18H20"
        case "sequential": return "M4 6H20M4 12H20M4 18H19M16 15L19 18L16 21"
        case "repeat": return "M3 11Q3 6 8 6H20L17 3M17 9L20 6M21 13Q21 18 16 18H4L7 21M7 15L4 18"
        case "shuffle": return "M3 6C12 6 12 18 18 18H21L18 15M18 21L21 18M3 18Q7 18 10 14M14 9Q16 6 18 6H21L18 3M18 9L21 6"
        case "speaker": case "speakerMuted":
            return "M3 9H7L12 5V19L7 15H3Z" + (k === "speaker" ? "M15 9Q18 12 15 15M18 6Q24 12 18 18" : "M16 10L21 15M21 10L16 15")
        default: return ""
        }
    }
    Shape {
        width: 24
        height: 24
        anchors.centerIn: parent
        scale: Math.min(mark.width, mark.height) / 24
        preferredRendererType: Shape.CurveRenderer
        ShapePath {
            strokeColor: mark.solid ? "transparent" : mark.ink
            fillColor: mark.solid ? mark.ink : "transparent"
            strokeWidth: mark.kind === "brand" ? 2.8 : 1.85
            capStyle: ShapePath.RoundCap
            joinStyle: ShapePath.RoundJoin
            PathSvg { path: mark.drawing(mark.kind) }
        }
    }
}
