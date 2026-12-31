.pragma library

// Background, vinyl, reflected light, rim, label, meter and two wave pigments.
// The art direction is independent of the PCM mapping and motion clock.
const styles = {
    walnut: {
        title: "高雅写实", paper: "#261912", backing: "walnut.png", tint: "#2b130907",
        vinyl: "#0b0a0c", light: "#f6e3c8", rim: "#dfba7f", label: "#87392a",
        spectrum: "#ffe0a2", crest: "#ffdb99", halo: "#ebac64", words: "#fff3df",
        lighting: 0
    },
    ink: {
        title: "竹林水墨", paper: "#f3f1e6", backing: "ink.png", tint: "#26e7ede6",
        vinyl: "#0b1d1b", light: "#bad9c7", rim: "#9eb8a3", label: "#97af9b",
        spectrum: "#112c28", crest: "#040504", halo: "#090a09", words: "#101916",
        lighting: 1
    },
    neon: {
        title: "科幻霓虹", paper: "#040716", backing: "neon.png", tint: "#10071238",
        vinyl: "#050a1b", light: "#739dff", rim: "#6ae5ff", label: "#353389",
        spectrum: "#71e4ff", crest: "#68eaff", halo: "#6957ff", words: "#e5f5ff",
        lighting: 2
    },
    beach: {
        title: "夏日沙滩", paper: "#f8dfba", backing: "beach.png", tint: "transparent",
        vinyl: "#002e4b", light: "#ade7ed", rim: "#f1ffed", label: "#97af9b",
        spectrum: "#ffffec", crest: "#583014", halo: "#b07e50", words: "#101916",
        lighting: 1
    },
    lotus: {
        title: "荷塘听雨", paper: "#052b24", backing: "lotus.png", tint: "transparent",
        vinyl: "#003225", light: "#b1e6b3", rim: "#dfc47d", label: "#907958",
        spectrum: "#f3d890", crest: "#c6f1d5", halo: "#67c4ad", words: "#fff7e2",
        lighting: 3, visitor: "koi"
    },
    train: {
        title: "末班电车", paper: "#081829", backing: "train.png", tint: "transparent",
        vinyl: "#071223", light: "#83a5c9", rim: "#8da7bb", label: "#463323",
        spectrum: "#ffe2b0", crest: "#ffe6c4", halo: "#7496ce", words: "#fff6e9",
        lighting: 4
    },
    nap: {
        title: "窗边午睡", paper: "#f2ddbb", backing: "nap.png", tint: "transparent",
        vinyl: "#86410d", light: "#ffcf7f", rim: "#ffcb68", label: "#eace94",
        spectrum: "#75360e", crest: "#68330f", halo: "#a85920", words: "#40250f",
        lighting: 5, visitor: "paw"
    },
    snow: {
        title: "雪原来客", paper: "#deebfb", backing: "snow.png", tint: "transparent",
        vinyl: "#7ca0c5", light: "#daefff", rim: "#f7fdff", label: "#7193ad",
        spectrum: "#23456d", crest: "#173c65", halo: "#5383ad", words: "#152e4b",
        lighting: 6, visitor: "fox"
    },
    deep: {
        title: "深海鲸歌", paper: "#03263e", backing: "deep.png", tint: "transparent",
        vinyl: "#02182b", light: "#66daeb", rim: "#bfeeff", label: "#08597a",
        spectrum: "#91eafa", crest: "#9ee8ff", halo: "#45bfcf", words: "#f0faff",
        lighting: 7
    },
    study: {
        title: "旧日书房", paper: "#d6a168", backing: "study.png", tint: "transparent",
        vinyl: "#071f15", light: "#baa560", rim: "#f4c679", label: "#efdbb3",
        spectrum: "#322814", crest: "#634019", halo: "#f9d38e", words: "#211a0e",
        lighting: 8
    }
}

function keys() {
    return Object.keys(styles)
}

function isWorld(key) {
    const light = get(key).lighting
    return light >= 3 && light <= 6
}

function get(key) {
    return styles[key] || styles.ink
}
