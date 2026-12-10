import {handConfig} from "./config.mjs";

const distance = (a, b) => Math.hypot(a.x - b.x, a.y - b.y);
const valid = p => Number.isFinite(p?.x) && Number.isFinite(p.y);
const tips = [8, 12, 16, 20];

export function fingerPose(points, palm, config = handConfig) {
    if (!(palm > 0)) return null;
    const wrist = points[0];
    let bent = 0, raised = 0;
    for (let i = 0; i < tips.length; i++) {
        const tip = points[tips[i]], joint = points[tips[i] - 2];
        if (!valid(tip) || !valid(joint)) return null;
        const reach = (distance(wrist, tip) - distance(wrist, joint)) / palm;
        if (reach < config.fingerCurlRatio) bent |= 1 << i;
        if (reach > config.fingerExtendRatio) raised |= 1 << i;
    }
    if (bent === 15) {
        const thumb = points[4], joint = points[3];
        if (valid(joint) && valid(thumb)) {
            const reach = distance(thumb, joint);
            if (reach >= palm * config.thumbExtendRatio &&
                (joint.y - thumb.y) >= reach * config.thumbUpAlignment) return "thumbs_up";
        }
        return "fist";
    }
    if (raised === 1 && bent === 14) return "point";
    if (raised === 3 && bent === 12) return "scissors";
    if (raised === 15 || raised === 7 || raised === 11 || raised === 13 || raised === 14) return "palm";
    return "partial";
}

function reversals(travel, windowMs, count) {
    let extremum, direction;
    const turns = [];
    function reset() {
        extremum = undefined;
        direction = 0;
        turns.length = 0;
    }
    reset();
    return {reset, sample(value, now) {
        if (extremum === undefined) { extremum = value; return false; }
        const delta = value - extremum;
        const sign = Math.sign(delta);
        if (direction && sign === direction) extremum = value;
        else if (Math.abs(delta) >= travel) {
            if (direction) {
                while (turns.length && now - turns[0] > windowMs) turns.shift();
                turns.push(now);
            }
            extremum = value;
            direction = sign;
            if (direction && turns.length >= count) {
                turns.length = 0;
                return true;
            }
        }
        return false;
    }};
}

export function createGestureTracker(config = handConfig) {
    const wave = reversals(config.waveTravel, config.waveWindowMs, config.waveTurns);
    const shakeX = reversals(config.shakeTravel, config.shakeWindowMs, config.shakeTurns);
    const shakeY = reversals(config.shakeTravel, config.shakeWindowMs, config.shakeTurns);
    const palmHistory = [], dragHistory = [], pokes = [];
    let pose, settled, poseAt, pointAt, originX, originY, absentAt, lastAt, wasPresent, gamePose, previousGrabbed;

    function resetMotion() {
        wave.reset();
        shakeX.reset();
        shakeY.reset();
        palmHistory.length = dragHistory.length = 0;
        pose = gamePose = pointAt = null;
        settled = previousGrabbed = false;
    }

    function reset() {
        resetMotion();
        pokes.length = 0;
        lastAt = absentAt = null;
        wasPresent = false;
    }

    function remember(samples, sample, now, windowMs) {
        while (samples.length && now - samples[0].at > windowMs) samples.shift();
        if (sample) samples.push(sample);
    }

    function update(landmarks, point, now, {onStage, grabbed, hits, shape, game} = {}) {
        if (lastAt != null && now <= lastAt) return null;
        if (lastAt != null && now - lastAt > config.gestureGapMs) resetMotion();
        lastAt = now;
        if (!point || !Array.isArray(landmarks) || !valid(landmarks[0]) || !valid(landmarks[9])) {
            if (wasPresent) absentAt ??= now;
            resetMotion();
            return null;
        }
        const returned = absentAt != null && now - absentAt > config.handReturnMs;
        absentAt = null;
        wasPresent = true;
        const wrist = landmarks[0], palm = distance(wrist, landmarks[9]);
        shape ??= fingerPose(landmarks, palm, config);
        gamePose = shape === "fist" || shape === "palm" || shape === "scissors" ? shape : null;
        if (game) return null;
        const {phase, x, y} = point;
        if (grabbed && (phase === "drag" || phase === "release")) {
            if (!previousGrabbed) {
                resetMotion();
                previousGrabbed = true;
            }
            if (phase === "drag") {
                while (dragHistory.length > 1 && now - dragHistory[1].at >= config.throwWindowMs) dragHistory.shift();
                dragHistory.push({x: 1 - wrist.x, y: wrist.y, at: now});
                const horizontal = shakeX.sample(1 - wrist.x, now);
                const vertical = shakeY.sample(wrist.y, now);
                if (!horizontal && !vertical) return null;
                shakeX.reset();
                shakeY.reset();
                return {kind: "shake_while_grabbed"};
            }
            // The wrist avoids apparent throws caused by opening the fingers.
            const endX = 1 - wrist.x, endY = wrist.y;
            const cutoff = now - config.throwWindowMs;
            while (dragHistory.length > 1 && dragHistory[1].at <= cutoff) dragHistory.shift();
            const first = dragHistory[0];
            const next = dragHistory[1] ?? {x: endX, y: endY, at: now};
            resetMotion();
            if (!first || now - next.at > config.throwWindowMs) return null;
            const fraction = Math.max(0, (cutoff - first.at) / (next.at - first.at));
            const seconds = (now - Math.max(first.at, cutoff)) / 1000;
            const vx = (endX - first.x - (next.x - first.x) * fraction) / seconds;
            const vy = (endY - first.y - (next.y - first.y) * fraction) / seconds;
            return Math.hypot(vx, vy) >= config.throwSpeed ? {kind: "throw", vx, vy} : null;
        }
        if (!onStage || (phase !== "hover" && phase !== "fist")) {
            resetMotion();
            return null;
        }
        if (previousGrabbed) resetMotion();
        if (shape === "palm" && phase === "hover") {
            remember(palmHistory, null, now, config.highFiveWindowMs);
            let minimum = palm;
            for (const sample of palmHistory) minimum = Math.min(minimum, sample.palm);
            palmHistory.push({palm, at: now});
            const waved = wave.sample(wrist.x, now);
            if (minimum > 0 && palm > minimum && palm >= minimum * (1 + config.highFiveGrowth)) {
                palmHistory.length = 0;
                wave.reset();
                return {kind: "high_five"};
            }
            if (waved) return {kind: "wave"};
        } else {
            wave.reset();
            palmHistory.length = 0;
        }
        if (pose !== shape) {
            pose = shape;
            poseAt = now;
            settled = false;
            pointAt = null;
        }
        if (shape === "point") {
            const index = landmarks[8];
            const ix = 1 - index.x, iy = index.y;
            if (!hits?.(ix, iy)) {
                pointAt = null;
                settled = false;
            } else if (pointAt === null || Math.hypot(ix - originX, iy - originY) > config.pokeRadius) {
                pointAt = now;
                originX = ix;
                originY = iy;
            } else if (!settled && now - pointAt >= config.pokeHoldMs) {
                settled = true;
                remember(pokes, {at: now}, now, config.pokeRepeatWindowMs);
                return {kind: "poke", repeated: pokes.length >= config.pokeRepeatCount};
            }
        } else if (!settled && now - poseAt >= config.poseHoldMs && (shape === "thumbs_up" || shape === "scissors")) {
            settled = true;
            return {kind: shape === "scissors" ? "v_sign" : "thumbs_up"};
        }
        return returned ? {kind: "hand_return", x, y} : null;
    }

    reset();
    return {update, reset, get gamePose() { return gamePose; }};
}
