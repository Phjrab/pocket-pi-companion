export function clockText(milliseconds) {
    const seconds = Math.floor(Math.max(0, milliseconds) / 1000);
    return [Math.floor(seconds / 3600), Math.floor(seconds / 60) % 60, seconds % 60]
        .map(part => String(part).padStart(2, "0")).join(":");
}

export function lightPercent(raw, dark, bright) {
    const validADC = value => Number.isInteger(value) && value >= 0 && value <= 1023;
    if (![raw, dark, bright].every(validADC) || dark === bright) return null;
    return Math.round(Math.max(0, Math.min(1, (raw - dark) / (bright - dark))) * 100);
}

export function lightMode(light, previous) {
    if (light === null) return null;
    return light < (previous === "evening" ? 34 : 28) ? "evening" : "morning";
}
