// A note timeline shared by the visual stage and browser audio preview.
export const maxScoreBytes = 4 * 1024 * 1024;
export function parseScore(text) {
    const score = JSON.parse(text);
    if (!score || typeof score.title !== "string" || !score.title.trim() ||
            [...score.title.trim()].length > 80 || !Array.isArray(score.notes) ||
            !score.notes.length || score.notes.length > 4096 ||
            score.notes.some(note => !Array.isArray(note) || note.length !== 2 ||
                !Number.isInteger(note[0]) || (note[0] !== 0 && (note[0] < 48 || note[0] > 84)) ||
                !Number.isInteger(note[1]) || note[1] < 40 || note[1] > 10000) ||
            score.notes.reduce((total, note) => total + note[1], 0) > 600000) {
        throw new Error("곡 제목 또는 음표 형식이 맞지 않거나, 재생 시간이 10분을 넘어요.");
    }
    return {title: score.title.trim(), notes: score.notes};
}

export function noteStarts(notes) {
    const starts = [0];
    for (const [, length] of notes) starts.push(starts.at(-1) + length);
    return starts;
}

export function noteIndex(starts, elapsed) {
    if (elapsed < 0 || elapsed >= starts.at(-1)) return -1;
    let low = 0, high = starts.length - 1;
    while (low + 1 < high) {
        const mid = (low + high) >> 1;
        if (starts[mid] > elapsed) high = mid;
        else low = mid;
    }
    return low;
}

// Schedule only a short window of notes; a long score must not allocate all
// of its oscillator nodes at once. If the tab sleeps, skip fully elapsed notes.
export function fillPreview(events, cursor, clockMs, lookAheadMs, play) {
    while (cursor < events.length && events[cursor].start < clockMs + lookAheadMs) {
        const {start, length, pitch} = events[cursor++];
        const at = Math.max(clockMs, start), remaining = start + length - at;
        if (pitch && remaining > 2) play(pitch, at, remaining);
    }
    return cursor;
}

// A gentler browser audition. Pi GPIO still receives the same note timing.
export function shapePreviewGain(param,start,duration) {
    const attack=Math.min(.012,duration*.24), release=Math.min(.032,duration*.28);
    param.setValueAtTime(.0001,start);
    param.linearRampToValueAtTime(.035,start+attack);
    param.exponentialRampToValueAtTime(.014,start+duration-release);
    param.exponentialRampToValueAtTime(.0001,start+duration);
}
