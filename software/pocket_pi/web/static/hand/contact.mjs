// Distances are fractions of the stage. Ignore jumps across gaps in tracking.
export function createContactTracker() {
    let previous, entered, touched = false, cooldown = 0, distance = 0;
    function reset() {
        previous = null;
        entered = null;
        distance = 0;
        touched = false;
    }
    reset();
    return {reset, update(point, now, hits) {
        const before = previous;
        const elapsed = before ? now - before.time : 0;
        if (elapsed > 350) reset();
        const dx = before ? point.x - before.x : 0, dy = before ? point.y - before.y : 0;
        const step = Math.hypot(dx, dy);
        const contact = hits(point.x, point.y);
        const continuous = elapsed > 0 && elapsed <= 350 && step < .35;
        previous = {...point, time: now};
        let reaction;
        if (continuous && now >= cooldown && step >= .075 && step * 1000 / elapsed >= .65 &&
            (contact || hits(point.x - dx / 2, point.y - dy / 2))) {
            reaction = "swat";
        }
        if (contact) {
            if (entered == null) entered = now;
            else if (continuous && step > .004) distance += step;
            if (!reaction && !touched && now >= cooldown &&
                (now - entered >= 650 || (now - entered >= 200 && distance >= .035))) reaction = "pet";
        } else {
            entered = null;
            touched = false;
            distance = 0;
        }
        if (reaction) {
            cooldown = now + 1150;
            touched = true;
        }
        return reaction;
    }};
}
