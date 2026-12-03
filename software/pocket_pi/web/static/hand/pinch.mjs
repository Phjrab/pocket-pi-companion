const GRAB_RATIO = .25;
const RELEASE_RATIO = .40;

function distance(a, b) {
    return Math.hypot(a.x - b.x, a.y - b.y);
}

function clampUnit(value) {
    return Math.min(1, Math.max(0, value));
}

export function createPinchTracker() {
    let armed = false;
    let pinching = false;
    let open = false;

    function reset() {
        open = false;
        armed = false;
        pinching = false;
    }

    function update(landmarks) {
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
        if (pinching) {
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
