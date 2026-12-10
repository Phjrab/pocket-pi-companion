// Hand-tracking settings. Defaults are the deployed values; with ?handdebug=1 a
// measurement run may override them, e.g. ?handdebug=1&handcfg=frameWidth:480
export const handConfig = Object.freeze({
    // Width of the frame copied to the model worker (height keeps the aspect).
    // 0 sends the camera frame unscaled.
    frameWidth: 320,
});

export function handConfigFrom(search = "") {
    const params = new URLSearchParams(search);
    const config = {...handConfig};
    if (params.get("handdebug") !== "1") return config;
    for (const pair of (params.get("handcfg") ?? "").split(",")) {
        const [key, raw] = pair.split(":");
        if (!Object.hasOwn(handConfig, key) || raw === undefined) continue;
        const fallback = handConfig[key];
        const value = typeof fallback === "number" ? Number(raw) : raw;
        if (typeof fallback !== "number" || Number.isFinite(value)) config[key] = value;
    }
    return config;
}
