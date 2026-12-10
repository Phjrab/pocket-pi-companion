// Cursor display smoothing. Gesture decisions (pinch, menu, drag, petting)
// keep using the unfiltered tracker point; only the drawn cursor is filtered.

function alpha(cutoff, dt) {
    const tau = 1 / (2 * Math.PI * cutoff);
    return 1 / (1 + tau / dt);
}

// One Euro filter (Casiez et al. 2012) for one coordinate. Units are screen
// fractions per second, so beta is larger than for pixel coordinates.
export function createOneEuro({minCutoff = 1, beta = 10, dCutoff = 1} = {}) {
    let last = null, derivative = 0, time = null;
    return {
        reset() { last = null; derivative = 0; time = null; },
        filter(value, now) {
            if (last == null || !(now > time)) {
                last = value;
                time = now;
                return value;
            }
            const dt = (now - time) / 1000;
            const raw = (value - last) / dt;
            derivative += alpha(dCutoff, dt) * (raw - derivative);
            const cutoff = minCutoff + beta * Math.abs(derivative);
            last += alpha(cutoff, dt) * (value - last);
            time = now;
            return last;
        },
    };
}

export function createPointSmoother(options) {
    const x = createOneEuro(options), y = createOneEuro(options);
    return {
        reset() { x.reset(); y.reset(); },
        filter(point, now) { return {x: x.filter(point.x, now), y: y.filter(point.y, now)}; },
    };
}
