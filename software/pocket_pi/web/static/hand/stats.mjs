// Hand-tracking latency telemetry. Loaded only with ?handdebug=1, so the
// default home page pays nothing beyond one null check per frame.
const WINDOW = 120;

function percentile(values, fraction) {
    if (!values.length) return null;
    const sorted = [...values].sort((a, b) => a - b);
    const index = Math.min(sorted.length - 1, Math.max(0, Math.ceil(fraction * sorted.length) - 1));
    return Math.round(sorted[index] * 10) / 10;
}

function spread(values) {
    return {p50: percentile(values, .5), p95: percentile(values, .95)};
}

export function createHandStats({size = WINDOW, now = () => performance.now()} = {}) {
    const samples = [];
    const info = {delegate: null, frameWidth: null, frameHeight: null};
    let frames = 0, dropped = 0, draws = 0, drawStart = null;

    return {
        info,
        frame() { frames++; },
        drop() { dropped++; },
        draw(time) {
            drawStart ??= time;
            draws++;
        },
        // Times are performance.now() milliseconds of one processed frame.
        record({frame, send, result, apply, infer, hand = true}) {
            samples.push({frame, send, result, apply, infer, hand});
            if (samples.length > size) samples.shift();
        },
        reset() {
            samples.length = 0;
            frames = dropped = draws = 0;
            drawStart = null;
        },
        summary() {
            const valid = samples.filter(s => [s.frame, s.send, s.result, s.apply].every(Number.isFinite));
            const span = valid.length > 1 ? valid.at(-1).apply - valid[0].apply : 0;
            return {
                samples: valid.length,
                // Frame capture (or expected display) to the cursor and gesture update.
                total: spread(valid.map(s => s.apply - s.frame)),
                wait: spread(valid.map(s => s.send - s.frame)),
                worker: spread(valid.map(s => s.result - s.send)),
                infer: spread(valid.filter(s => Number.isFinite(s.infer)).map(s => s.infer)),
                apply: spread(valid.map(s => s.apply - s.result)),
                // Gap between cursor updates; a moving hand waits up to this long on top of total.
                gap: spread(valid.slice(1).map((s, i) => s.apply - valid[i].apply)),
                handRate: valid.length ? Math.round(valid.filter(s => s.hand).length / valid.length * 1000) / 1000 : null,
                hz: span > 0 ? Math.round((valid.length - 1) / span * 10000) / 10 : null,
                // Cursor redraws per second, including predicted frames between results.
                drawHz: drawStart != null && now() > drawStart ? Math.round(draws / (now() - drawStart) * 10000) / 10 : null,
                videoFrames: frames,
                skippedFrames: dropped,
                ...info,
                at: Math.round(now()),
            };
        },
    };
}

export function mountHandStatsOverlay(stats, document) {
    const host = document.defaultView;
    const panel = document.createElement("pre");
    panel.id = "hand-debug";
    panel.style.cssText = "position:fixed;right:6px;bottom:6px;z-index:2147483647;margin:0;padding:6px 8px;" +
        "font:11px/1.35 ui-monospace,monospace;color:#e8fff0;background:rgba(0,0,0,.72);border-radius:6px;pointer-events:none";
    document.body.append(panel);
    const timer = host.setInterval(() => {
        const s = stats.summary();
        const ms = v => v == null ? "–" : v.toFixed(0);
        panel.textContent = `hand ${s.hz ?? "–"} Hz  ${s.delegate ?? "?"}  n=${s.samples}\n` +
            `total p50 ${ms(s.total.p50)} p95 ${ms(s.total.p95)} ms\n` +
            `infer p50 ${ms(s.infer.p50)} p95 ${ms(s.infer.p95)} ms`;
    }, 500);
    Object.defineProperty(host, "__handStats", {configurable: true, get: () => stats.summary()});
    host.__handStatsReset = () => stats.reset();
    return () => { host.clearInterval(timer); panel.remove(); };
}
