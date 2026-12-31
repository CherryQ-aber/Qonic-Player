.pragma library

function normalizePreset(preset) {
    return preset === "pulse" || preset === "flow" || preset === "osu" || preset === "echo" || preset === "rave" || isFilament(preset)
        ? preset : "pulse"
}

function isFilament(preset) {
    return preset === "nexus" || preset === "aether"
}

function supportsCoreSize(preset) {
    return preset !== "osu" && preset !== "echo" && preset !== "rave"
}

function rhythmEnabled(appearance) {
    return appearance.visualPreset === "echo" ? appearance.echo?.echoCoreRhythm === true
                                              : appearance.coreRhythm !== false
}

function effectiveSpectrumStyle(preset, stored) {
    if (preset === "echo" || preset === "rave")
        return preset
    if (isFilament(preset))
        return "filaments"
    return stored === "off" ? "off" : "orbit"
}
