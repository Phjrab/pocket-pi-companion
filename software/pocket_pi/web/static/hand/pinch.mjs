const GRAB_RATIO = .25;
const RELEASE_RATIO = .40;

function distance(a, b) {
    return Math.hypot(a.x - b.x, a.y - b.y);
}

function clampUnit(value) {
    return Math.min(1, Math.max(0, value));
}

// Compare each fingertip with its middle joint relative to the wrist. The
// palm-scaled margin works in either hand orientation and ignores jitter.
function fingerPose(landmarks, palm) {
    let curled = 0, extended = 0;
    for (const tip of [8, 12, 16, 20]) {
        const joint = landmarks[tip - 2], end = landmarks[tip];
        if (![joint, end].every(p => Number.isFinite(p?.x) && Number.isFinite(p?.y))) return null;
        const reach = (distance(landmarks[0], end) - distance(landmarks[0], joint)) / palm;
        if (reach < -.10) curled++;
        if (reach > .22) extended++;
    }
    if (curled === 4) return "fist";
    if (extended >= 3) return "palm";
    return "partial";
}

// A fist must be held fistHoldMs (first to last fist sample) before opening
// the hand counts as "spread"; a gap longer than fistGapMs forgets the fist.
// Both are times, so the decision no longer depends on the frame rate.
export const FIST_TIMING = Object.freeze({fistHoldMs: 100, fistGapMs: 650});

export function createPinchTracker({fistHoldMs = FIST_TIMING.fistHoldMs, fistGapMs = FIST_TIMING.fistGapMs} = {}) {
    let armed = false;
    let pinching = false;
    let open = false;
    let fistSince = null, lastFist = -Infinity;

    function reset() {
        fistSince = null;
        lastFist = -Infinity;
        open = false;
        armed = false;
        pinching = false;
    }

    function update(landmarks, now = performance.now()) {
        const wrist = landmarks?.[0], thumbTip = landmarks?.[4];
        const indexTip = landmarks?.[8], middleBase = landmarks?.[9];
        if (!Array.isArray(landmarks) || ![wrist, thumbTip, indexTip, middleBase].every(point =>
            Number.isFinite(point?.x) && Number.isFinite(point?.y))) {
            reset();
            return null;
        }

        // The wrist-to-middle-knuckle distance adjusts thresholds for hand size and distance.
        const palm = distance(wrist, middleBase);
        const ratio = distance(thumbTip, indexTip) / palm;
        if (!Number.isFinite(palm) || !Number.isFinite(ratio)) {
            reset();
            return null;
        }

        open = ratio >= RELEASE_RATIO;
        let phase = "hover";
        const pose = fingerPose(landmarks, palm);
        if (!pose || now - lastFist > fistGapMs) fistSince = null;
        if (pose === "fist") {
            lastFist = now;
            fistSince ??= now;
            phase = "fist";
            armed = pinching = open = false;
        } else if (fistSince != null && pose === "palm" && open) {
            phase = lastFist - fistSince >= fistHoldMs ? "spread" : "hover";
            fistSince = null;
            armed = true;
        } else if (fistSince != null) {
            phase = "fist";
            open = false;
        } else if (pinching) {
            pinching = ratio < RELEASE_RATIO;
            phase = pinching ? "drag" : "release";
        } else if (ratio >= RELEASE_RATIO) {
            armed = true;
        } else if (armed && ratio <= GRAB_RATIO) {
            pinching = true;
            phase = "grab";
        }

        // Camera landmarks are unmirrored; only screen X is mirrored.
        return {
            x: clampUnit(1 - (thumbTip.x + indexTip.x) / 2),
            y: clampUnit((thumbTip.y + indexTip.y) / 2),
            phase,
        };
    }

    return {update, reset, get open() { return open; }};
}
