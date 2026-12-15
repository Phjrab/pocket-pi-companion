import {openWebcam} from "../ui/webcam.mjs";

import {handConfigFrom} from "./config.mjs";
import {createContactTracker} from "./contact.mjs";
import {createGestureTracker} from "./gestures.mjs";
import {createRpsGame} from "./game.mjs";
import {createCursorPredictor, createPointSmoother} from "./smoothing.mjs";

const cameraOptions = {
    audio: false,
    video: {width: {ideal: 640, max: 640}, height: {ideal: 480, max: 480}, frameRate: {ideal: 30, max: 30}},
};
const readyMessage = "쓰다듬거나 주먹을 쥐었다 펴 보세요. 손가락을 모으면 잡거나 메뉴를 선택해요.";
const validPoint = point => Number.isFinite(point?.x) && Number.isFinite(point.y) &&
    point.x >= 0 && point.x <= 1 && point.y >= 0 && point.y <= 1;

async function loadPipeline(signal, config) {
    const [{createHandDetector}, {createPinchTracker}] = await Promise.all([import("./detector.mjs"), import("./pinch.mjs")]);
    signal.throwIfAborted();
    const tracker = createPinchTracker({fistHoldMs: config.fistHoldMs, fistGapMs: config.fistGapMs, config});
    const {delegate, minHandDetectionConfidence, minHandPresenceConfidence, minTrackingConfidence} = config;
    return {tracker, detector: await createHandDetector({signal, frameWidth: config.frameWidth,
        options: {delegate, minHandDetectionConfidence, minHandPresenceConfidence, minTrackingConfidence}})};
}

function stopStream(stream) {
    for (const track of stream?.getTracks() ?? []) track.stop();
}

function closeDetector(detector) {
    try { detector?.close(); } catch { /* Cleanup must finish. */ }
}

export function mountHandControls({toggle, status, cursor, video, getStage, menu}, load = loadPipeline) {
    const host = toggle.ownerDocument.defaultView;
    const config = handConfigFrom(host.location?.search);
    let active = null;
    const feedback = {
        wave: "인사했어요!", poke: "콕 눌렀어요.", thumbs_up: "칭찬했어요!", v_sign: "브이!",
        shake_while_grabbed: "어지러워요.", throw: "캐릭터가 미끄러져요.", high_five: "하이파이브!",
        hand_return: "손이 다시 보였어요.",
    };
    const game = createRpsGame(host, config, {
        ready: () => Boolean(active?.tracker && getStage() === active.stage),
        tick: count => active.stage.handEffect?.("countdown_" + count),
        describe: message => announce(active, message, 4200),
        ended() {
            active.tracker.reset?.();
            active.gestures.reset();
        },
        result(outcome, score) {
            active.stage.handReact?.("rps_" + outcome);
            active.stage.handEffect?.("rps_score", score);
        },
    });
    // ?handdebug=1 loads the latency telemetry; otherwise nothing is imported or recorded.
    const debugStats = new URLSearchParams(host.location?.search ?? "").get("handdebug") === "1" ?
        import("./stats.mjs").then(({createHandStats, mountHandStatsOverlay}) => {
            const stats = createHandStats();
            mountHandStatsOverlay(stats, toggle.ownerDocument);
            return stats;
        }) : null;

    function describe(message) {
        if (status.textContent !== message) status.textContent = message;
        status.hidden = !message;
    }

    function announce(run, message, duration) {
        run.feedback = message;
        run.feedbackUntil = host.performance.now() + duration;
        describe(message);
    }

    function release(run, position = run.position) {
        if (!run.grabbed) return;
        run.grabbed = false;
        run.stage.handDrag("release", position.x, position.y);
    }

    function stop(message = "") {
        const run = active;
        if (!run) return;
        game.cancel();
        active = null;
        menu?.reset();
        run.lifecycle.abort();
        run.cancelFrame?.();
        if (run.drawing) host.cancelAnimationFrame(run.drawing);
        host.clearInterval(run.watchdog);
        host.clearTimeout(run.setupTimeout);
        stopStream(run.stream);
        if (run.stream && video.srcObject === run.stream) {
            video.pause();
            video.srcObject = null;
        }
        closeDetector(run.detector);
        cursor.hidden = true;
        cursor.removeAttribute("data-grabbed");
        toggle.setAttribute("aria-pressed", "false");
        try { release(run); } catch { /* The stage may already be gone. */ }
        let returned = false;
        if (run.tookControl) {
            try { returned = run.stage.handDrag("reset", run.position.x, run.position.y); } catch { /* The stage may already be gone. */ }
        }
        const resetMessage = returned && run.moved ? "캐릭터가 원래 위치로 돌아왔어요." : "";
        describe([message, resetMessage].filter(Boolean).join(" "));
    }

    function sync() {
        const stage = getStage();
        if (active && active.stage !== stage) stop();
        toggle.disabled = !stage;
    }

    function drawCursor(point) {
        cursor.style.left = `${point.x * 100}%`;
        cursor.style.top = `${point.y * 100}%`;
    }

    // Between results, draw the cursor every display frame from a short
    // extrapolation of the last two results (see smoothing.mjs).
    function animateCursor(run) {
        if (run.drawing || typeof host.requestAnimationFrame !== "function") return;
        run.drawing = host.requestAnimationFrame(function draw(time) {
            run.drawing = null;
            if (active !== run || cursor.hidden) return;
            const point = run.predictor.at(time);
            if (point) {
                drawCursor(point);
                run.stats?.draw(time);
            }
            run.drawing = host.requestAnimationFrame(draw);
        });
    }

    function updateGesture(run, landmarks, captured = host.performance.now()) {
        const point = run.tracker.update(landmarks);
        const now = host.performance.now();
        if (!validPoint(point)) {
            run.gestures.update(null, null, captured);
            game.sample(null, captured);
            release(run);
            menu?.clear();
            run.contact.reset();
            run.smoother.reset();
            run.predictor.reset();
            cursor.hidden = true;
            cursor.removeAttribute("data-grabbed");
            if (!game.active && !(now < run.feedbackUntil)) describe(readyMessage);
            return;
        }
        const previous = run.position;
        run.position = point;
        const target = game.active ? null : menu?.locate(point, now);
        const onStage = target?.onStage ?? true;
        const shape = run.tracker.shape;
        const canPet = !game.active && !target?.button && onStage && point.phase === "hover" &&
            run.tracker.open !== false && shape !== "point" && shape !== "thumbs_up" && shape !== "scissors";
        if (!canPet) run.contact.reset();
        const gesture = run.gestures.update(landmarks, point, captured, {
            onStage: onStage && !target?.button, grabbed: run.grabbed, hits: run.stage.handHit,
            shape, game: game.active,
        });
        if (game.active) {
            game.sample(run.gestures.gamePose, captured);
        } else if (point.phase === "spread" && onStage && !target?.button && run.stage.handReact("surprise")) {
            release(run, point);
            run.contact.suppressPet();
            announce(run, "깜짝 놀랐어요!", 1200);
        } else if (point.phase === "grab" && target?.button) {
            if (target.armed) menu.activate(target.button, target.x);
            if (active !== run) return;
        } else if (point.phase === "grab" && onStage) {
            run.grabbed = run.stage.handDrag("grab", point.x, point.y) === true;
            run.tookControl ||= run.grabbed;
        } else if (point.phase === "drag" && run.grabbed) {
            if (!run.stage.handDrag("drag", point.x, point.y)) release(run, point);
            else run.moved ||= point.x !== previous.x || point.y !== previous.y;
        } else if (point.phase === "release" || point.phase === "fist" || point.phase === "spread") {
            release(run, point);
        }
        const reacted = gesture && (gesture.kind !== "shake_while_grabbed" || run.grabbed) &&
            run.stage.handReact?.(gesture.kind, gesture);
        if (reacted) {
            run.contact.suppressPet();
            if (["thumbs_up", "high_five"].includes(gesture.kind) && now >= (run.effectAt ?? -Infinity)) {
                run.effectAt = now + config.effectCooldownMs;
                run.stage.handEffect?.(gesture.kind);
            }
            announce(run, feedback[gesture.kind], 1200);
        }
        if (canPet && !reacted && run.stage.handHit) {
            const reaction = run.contact.update(point, now, run.stage.handHit);
            if (reaction && run.stage.handReact(reaction)) {
                run.feedback = "쓰다듬었어요.";
                run.feedbackUntil = now + 1000;
            }
        }
        // Keep gesture and scroll coordinates raw. Never extrapolate past a
        // snapped button or carry a jump in velocity into the next free frame.
        const snap = target?.cursor;
        if (snap || run.snapped) run.predictor.reset();
        run.snapped = Boolean(snap);
        const filtered = run.smoother.filter(point, now);
        const shown = snap ?? filtered;
        run.predictor.push(shown, now);
        drawCursor(shown);
        animateCursor(run);
        cursor.toggleAttribute("data-grabbed", run.grabbed);
        cursor.hidden = false;
        if (game.active) return;
        if (run.grabbed && !(now < run.feedbackUntil)) describe("손가락을 펴면 캐릭터를 놓아요.");
        else if (target?.button) describe("엄지와 검지를 모으면 선택해요.");
        else describe(now < run.feedbackUntil ? run.feedback : readyMessage);
    }

    async function detect(run, now, captured) {
        const mediaVersion = run.mediaVersion;
        run.detecting = true;
        run.lastDetection = now;
        try {
            const landmarks = await run.detector.detect(video, now);
            const result = run.stats && host.performance.now();
            if (active === run && getStage() === run.stage && run.mediaVersion === mediaVersion) {
                updateGesture(run, landmarks ?? null, captured);
                if (run.stats) {
                    const {send, infer} = run.detector.timing ?? {};
                    run.stats.record({frame: captured, send, result, apply: host.performance.now(), infer, hand: Boolean(landmarks)});
                }
            }
        } catch {
            if (active === run) stop("손동작을 인식하지 못했어요. 다시 켜 주세요.");
        } finally {
            run.detecting = false;
        }
        // A frame arrived while the model was busy: process the newest one now
        // instead of waiting for the next camera frame. Older frames are dropped.
        const next = run.waiting;
        run.waiting = null;
        if (next && active === run && run.mediaVersion === mediaVersion && getStage() === run.stage) {
            void detect(run, host.performance.now(), next.captured);
        }
    }

    function schedule(run) {
        function frame(now, identity, captured = now) {
            if (active !== run) return;
            if (getStage() !== run.stage) {
                sync();
                return;
            }
            schedule(run);
            if (run.track.muted || video.readyState < 2 || !Number.isFinite(identity) || identity === run.lastFrame) return;
            run.lastFrame = identity;
            run.lastFrameAt = now;
            run.stats?.frame();
            if (!run.detecting) void detect(run, now, captured);
            else {
                if (run.waiting) run.stats?.drop();
                run.waiting = {captured};
            }
        }
        if (typeof video.requestVideoFrameCallback === "function") {
            const handle = video.requestVideoFrameCallback((now, metadata) => frame(now,
                metadata.presentedFrames ?? metadata.mediaTime, metadata.captureTime ?? metadata.receiveTime ?? now));
            run.cancelFrame = () => video.cancelVideoFrameCallback(handle);
        } else {
            const handle = host.requestAnimationFrame(now => {
                const delivered = video.getVideoPlaybackQuality?.().totalVideoFrames;
                frame(now, delivered || video.currentTime);
            });
            run.cancelFrame = () => host.cancelAnimationFrame(handle);
        }
    }

    async function start() {
        const stage = getStage();
        if (active || !stage) return;
        const media = host.navigator.mediaDevices;
        if (!media?.getUserMedia) {
            describe("카메라는 localhost 또는 HTTPS에서 사용할 수 있어요.");
            return;
        }
        const run = {stage, gestures: createGestureTracker(config),
            contact: createContactTracker({holdMs: config.petHoldMs, strokeMs: config.petStrokeMs}),
            smoother: createPointSmoother({minCutoff: config.cursorMinCutoff, beta: config.cursorBeta}),
            predictor: createCursorPredictor({maxAheadMs: config.cursorMaxAheadMs}), lifecycle: new AbortController(), grabbed: false, lastDetection: -Infinity, mediaVersion: 0};
        active = run;
        toggle.setAttribute("aria-pressed", "true");
        describe("카메라 연결 중…");
        let loadingModel = false;
        try {
            const stream = await openWebcam(media, cameraOptions, run.lifecycle.signal,
                () => describe("웹캠 연결을 기다리는 중이에요."));
            if (active !== run || getStage() !== stage) {
                stopStream(stream);
                if (active === run) sync();
                return;
            }
            run.stream = stream;
            const track = stream.getVideoTracks()[0];
            if (!track || track.readyState === "ended") throw new Error("Camera unavailable");
            run.track = track;
            const {signal} = run.lifecycle;
            const reconnect = () => {
                if (active !== run) return;
                stop();
                if (getStage() === stage) void start();
            };
            track.addEventListener("ended", reconnect, {signal});
            track.addEventListener("mute", () => {
                run.mediaVersion++;
                if (!run.tracker) return;
                try { updateGesture(run, null); } catch { stop("손동작을 인식하지 못했어요. 다시 켜 주세요."); }
            }, {signal});
            video.addEventListener("error", () => stop("카메라 영상을 읽지 못했어요."), {signal});
            run.setupTimeout = host.setTimeout(() => stop("손동작 준비가 지연됐어요. 다시 켜 주세요."), 20_000);
            video.srcObject = stream;
            await video.play();
            if (active !== run) return;
            describe("손동작 인식 준비 중…");
            loadingModel = true;
            const pipeline = await load(signal, config);
            if (active !== run) {
                closeDetector(pipeline.detector);
                return;
            }
            run.stats = debugStats && await debugStats;
            if (active !== run) {
                closeDetector(pipeline.detector);
                return;
            }
            run.stats?.reset();
            if (run.stats) Object.assign(run.stats.info, {delegate: pipeline.detector.timing?.delegate ?? null,
                delegateFallback: pipeline.detector.timing?.fallback ?? null, config});
            host.clearTimeout(run.setupTimeout);
            Object.assign(run, pipeline, {lastFrameAt: host.performance.now()});
            run.watchdog = host.setInterval(() => {
                const now = host.performance.now();
                if (now - run.lastFrameAt > 1_200 && (track.muted || track.readyState === "ended")) reconnect();
                else if (now - run.lastFrameAt > 1_200) stop("카메라 영상이 멈췄어요. 다시 켜 주세요.");
                else if (run.detecting && now - run.lastDetection > 3_000) stop("손동작 인식이 멈췄어요. 다시 켜 주세요.");
            }, 250);
            describe(readyMessage);
            if (run.gameRequested) game.start();
            schedule(run);
        } catch (error) {
            if (active === run) stop(loadingModel ? "손동작 인식을 준비하지 못했어요." :
                error?.name === "NotAllowedError" ? "손동작에 카메라 권한이 필요해요." : "카메라 연결을 확인해 주세요.");
        }
    }

    toggle.addEventListener("click", () => {
        if (active) stop("손동작을 껐어요.");
        else void start();
    });
    sync();
    function resetPointer() {
        if (!active) return;
        game.cancel();
        active.gameRequested = false;
        release(active);
        if (active.tookControl) {
            active.stage.handDrag("reset", active.position.x, active.position.y);
            active.tookControl = active.moved = false;
        }
        active.mediaVersion++;
        active.contact.reset();
        active.gestures.reset();
        active.smoother.reset();
        active.predictor.reset();
        active.tracker?.reset?.();
        menu?.reset();
        cursor.removeAttribute("data-grabbed");
    }
    function startGame() {
        if (game.active) return false;
        if (!getStage()) {
            describe("카메라와 캐릭터를 사용할 수 있을 때 다시 시도해 주세요.");
            return false;
        }
        if (!active) void start();
        if (!active) return false;
        resetPointer();
        if (!active.tracker) {
            active.gameRequested = true;
            return true;
        }
        return game.start();
    }
    return {stop, sync, resetPointer, startGame, get stream() { return active?.stream?.active ? active.stream : null; }};
}
