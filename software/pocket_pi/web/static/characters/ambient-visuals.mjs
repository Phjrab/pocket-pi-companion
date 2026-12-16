// Exact ornament and ribbon colors in the reviewed evergreen renderer.
const decorations = [0xffb4a3, 0xf2ce81, 0xb9e0ff, 0xff888e, 0xd9f4cc, 0xfff0c9, 0xe8bc7b, 0xfff1b7];

function palette(needles, decorationColors) {
    const ornaments = new Map(decorations.map((color, index) => [color, decorationColors[index]]));
    const channel = (value, gain) => Math.min(255, Math.round(value * gain));
    return (red, green, blue) => {
        const color = (red << 16) | (green << 8) | blue;
        const ornament = ornaments.get(color);
        if (ornament !== undefined) return ornament;
        // Match the tree's green needles and keep the blue snow, sky, and distant trees.
        if (green < red + 32 || green < blue + 9) return color;
        return (channel(red, needles[0]) << 16) | (channel(green, needles[1]) << 8) | channel(blue, needles[2]);
    };
}

const treePalettes = new Map([
    ["dark", palette([.55, .52, .68], [0xffe2a4, 0xffdf79, 0xd8f3ff, 0xffaf90, 0xf2ffca, 0xfff4cc, 0xffc875, 0xffeda4])],
    ["normal", palette([.94, 1.02, .93], [0xffcbb6, 0xf3d087, 0xc5e4f4, 0xfb999b, 0xdaf0cb, 0xffe8c0, 0xdeae72, 0xf5d996])],
    ["bright", palette([1.15, 1.31, .78], [0xbd826e, 0xa98647, 0x789baf, 0xb76368, 0x93a980, 0xbd9c65, 0xc49962, 0xd2b27a])],
]);

// null is the intentional unobserved state. Other values are invalid messages.
export const isAmbientLevel = level => level === null || treePalettes.has(level);
export const treePalette = level => treePalettes.get(level);

const idleMoods = new Map([["dark", "sleepy"], ["bright", "happy"]]);

export function ambientIdleMood(state, level) {
    if (state.activity === "idle" && !state.emotion && !state.action && !state.reaction) return idleMoods.get(level);
}
