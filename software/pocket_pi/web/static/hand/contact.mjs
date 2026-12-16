// Distances are fractions of the stage. Ignore jumps across gaps in tracking.
// Petting fires after holdMs on the character, or after strokeMs with at
// least strokeDistance of continuous movement.
export const PET_TIMING = Object.freeze({holdMs: 650, strokeMs: 200, strokeDistance: .035, gapMs: 350, cooldownMs: 1150});

export function createContactTracker({holdMs = PET_TIMING.holdMs, strokeMs = PET_TIMING.strokeMs,
    strokeDistance = PET_TIMING.strokeDistance, gapMs = PET_TIMING.gapMs, cooldownMs = PET_TIMING.cooldownMs} = {}) {
    let previous, entered, touched = false, cooldown = 0, distance = 0;
    function reset() {
        previous = null;
        entered = null;
        distance = 0;
        touched = false;
    }
    reset();
    return {reset, suppressPet() { touched = true; }, update(point, now, hits) {
        const before = previous;
        const elapsed = before ? now - before.time : 0;
        if (elapsed > gapMs) reset();
        const dx = before ? point.x - before.x : 0, dy = before ? point.y - before.y : 0;
        const step = Math.hypot(dx, dy);
        const contact = hits(point.x, point.y);
        const continuous = elapsed > 0 && elapsed <= gapMs && step < .35;
        previous = {...point, time: now};
        let reaction;
        if (contact) {
            if (entered == null) entered = now;
            else if (continuous && step > .004) distance += step;
            if (!touched && now >= cooldown &&
                (now - entered >= holdMs || (now - entered >= strokeMs && distance >= strokeDistance))) reaction = "pet";
        } else {
            entered = null;
            touched = false;
            distance = 0;
        }
        if (reaction) {
            cooldown = now + cooldownMs;
            touched = true;
        }
        return reaction;
    }};
}
