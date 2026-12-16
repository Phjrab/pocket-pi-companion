// Desk Mate music.py PRESETS["carol"], long_tree_carol and TREE_STAR_*.
const carol = [
    [64, 240], [64, 240], [64, 480], [64, 240], [64, 240], [64, 480],
    [64, 240], [67, 240], [60, 240], [62, 240], [64, 720], [0, 240],
    [65, 240], [65, 240], [65, 240], [65, 240], [65, 240], [64, 240], [64, 240],
    [64, 120], [64, 120], [62, 240], [62, 240], [64, 240], [62, 480], [67, 480],
];
const frequency = pitch => pitch ? 440 * 2 ** ((pitch - 69) / 12) : 0;
const treeNotes = [...carol, ...carol, ...carol].map(([pitch, ms]) => [frequency(pitch), ms / 1000]);
const starAt = treeNotes.slice(0, 4).reduce((total, [, seconds]) => total + seconds, 0);
const chime = [81, 86, 91].map(pitch => [frequency(pitch), treeNotes[4][1] / 3]);
// Desk Mate hardware.py CAROL and NOTE_SECONDS use frequencies directly.
const snowNotes = [330, 330, 330, 0, 330, 330, 330, 0, 330, 392, 262, 294, 330]
    .map(pitch => [pitch, .24]);

export function exhibitScore(scene, device) {
    if (scene === "tree" && Array.isArray(device?.notes) && Number.isFinite(device.duration) &&
        Number.isFinite(device.starAt) && Array.isArray(device.chime)) {
        return {notes: device.notes.map(([pitch, ms]) => [frequency(pitch), ms / 1000]),
                duration: device.duration, starAt: device.starAt, chime: device.chime};
    }
    const notes = scene === "tree" ? treeNotes : snowNotes;
    return {
        notes, duration: notes.reduce((total, [, seconds]) => total + seconds, 0),
        starAt: scene === "tree" ? starAt : null,
        chime: scene === "tree" ? chime : [],
    };
}

// Adapted from Desk Mate static/desk.mjs scheduleNotes.
export function scheduleNotes(context, notes, start) {
    const sources = [];
    let at = start;
    for (const [pitch, duration] of notes) {
        if (pitch) {
            const oscillator = context.createOscillator();
            const gain = context.createGain();
            oscillator.frequency.value = pitch;
            gain.gain.setValueAtTime(.0001, at);
            gain.gain.exponentialRampToValueAtTime(.13, at + .012);
            gain.gain.exponentialRampToValueAtTime(.0001, at + duration * .8);
            oscillator.connect(gain).connect(context.destination);
            oscillator.start(at);
            oscillator.stop(at + duration * .83);
            sources.push(oscillator);
        }
        at += duration;
    }
    return sources;
}
