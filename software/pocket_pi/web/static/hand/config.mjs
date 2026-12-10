// Hand-tracking settings. Defaults are the deployed values; with ?handdebug=1 a
// measurement run may override them, e.g. ?handdebug=1&handcfg=frameWidth:480
export const handConfig = Object.freeze({
    // Width of the frame copied to the model worker (height keeps the aspect).
    // 0 sends the camera frame unscaled.
    frameWidth: 320,
    // MediaPipe delegate to try first. GPU falls back to CPU if it cannot start.
    delegate: "CPU",
    // In VIDEO mode a tracked hand skips palm detection while tracking stays
    // above minTrackingConfidence, so these also trade latency for robustness.
    minHandDetectionConfidence: .5,
    minHandPresenceConfidence: .5,
    minTrackingConfidence: .5,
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
