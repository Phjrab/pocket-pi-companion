// Desk Mate character-stage.mjs draws a 96×62 scene in 7×10 pixel cells.
export const sceneWidth = 672;
export const sceneHeight = 620;
export const isSeason = theme => theme === "evergreen" || theme === "tree";
export const lightingBackdrops = {
    neutral: "radial-gradient(ellipse at 50% 38%, #30433e 0%, #1b2b2a 62%, #172323 100%)",
    morning: "radial-gradient(ellipse at 46% 40%, #96775c 0%, #504a44 65%, #292d30 100%)",
    day: "radial-gradient(ellipse at 50% 38%, #66958b 0%, #3c6d67 65%, #294c4b 100%)",
    evening: "radial-gradient(ellipse at 56% 45%, #34486c 0%, #202c49 62%, #121a29 100%)",
};

export function fitScene(width, height) {
    const scale = Math.min(width / sceneWidth, height / sceneHeight);
    return {scale, left: (width - sceneWidth * scale) / 2, top: (height - sceneHeight * scale) / 2};
}

export function companionSeat(theme, time) {
    // The originals draw only scenery in both winter modes. Register the new seats
    // inside the globe (source bounds x=16..80) and to the right of the evergreen.
    if (theme !== "evergreen") return {x: 48 * 7, y: 49 * 10, width: 32 * 7};
    // The evergreen seat uses the same yaw, ground height and perspective as the tree.
    const yaw = time * .45 + .54;
    const front = 5 * Math.sin(yaw);
    const perspective = 106 / (106 - front);
    return {
        x: (73 - 5 * Math.cos(yaw) * perspective) * 7,
        y: (52 + front * .11) * 10,
        width: 31 * 7 * perspective,
    };
}
