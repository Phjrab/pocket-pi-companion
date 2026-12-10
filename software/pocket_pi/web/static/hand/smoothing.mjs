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

// Predict the cursor between inference results from the last two (filtered)
// results. Extrapolation never runs further ahead than one result interval
// (and at most maxAheadMs), then the cursor holds still until the next result.
export function createCursorPredictor({maxAheadMs = 50} = {}) {
    let previous = null, last = null;
    return {
        reset() { previous = last = null; },
        push(point, time) {
            previous = last;
            last = {x: point.x, y: point.y, time};
        },
        at(now) {
            if (!last) return null;
            if (!previous || !(last.time > previous.time)) return {x: last.x, y: last.y};
            const step = last.time - previous.time;
            const ahead = Math.min(Math.max(0, now - last.time), step, maxAheadMs);
            const clamp = value => Math.min(1, Math.max(0, value));
            return {x: clamp(last.x + (last.x - previous.x) * ahead / step),
                y: clamp(last.y + (last.y - previous.y) * ahead / step)};
        },
    };
}
