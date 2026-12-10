import {mountDeskExhibit} from "./exhibit.mjs";
import {companionSeat, fitScene, isSeason, lightingBackdrops} from "./season-layout.mjs";
import {ambientIdleMood, isAmbientLevel} from "./ambient-visuals.mjs";
import {offsetBox} from "./placement-geometry.mjs";
import {handConfigFrom} from "../hand/config.mjs";

const protocol = "pocket-pi-character";
const characters = new Map([
    ["chiikawa", "치이카와"], ["hachiware", "하치와레"], ["usagi", "우사기"],
]);
const activities = new Map([
    ["idle", "idle"], ["touch", "touch"], ["listen", "listen"], ["listening", "listen"],
    ["recording", "listen"], ["transcribing", "think"], ["think", "think"], ["thinking", "think"],
    ["speak", "talk"], ["speaking", "talk"], ["talk", "talk"], ["reply", "reply"],
    ["sleep", "sleep"], ["sleeping", "sleep"], ["error", "error"],
    ["tilt", "surprise"], ["dark", "sleep"],
]);
const emotions = new Set([
    "happy", "excited", "proud", "grateful", "affectionate", "curious", "playful", "shy",
    "surprised", "surprise", "worried", "sad", "disappointed", "frustrated", "relieved", "calm", "sleepy",
]);
const clips = new Set(["blink", "hop", "turn"]);
const handActivities = new Set(["idle", "sleep", "sleeping", "touch"]);
const handEmotions = Object.freeze({
    pet: "affectionate", surprise: "surprised", wave: "happy", poke: "curious", repeat_poke: "frustrated",
    thumbs_up: "proud", v_sign: "playful", shake_while_grabbed: "worried", throw: "surprised",
    high_five: "excited", hand_return: "curious", rps_win: "sad", rps_loss: "proud", rps_draw: "surprised",
});
const handOverrides = Object.freeze({
    chiikawa: {repeat_poke: "shy"},
    hachiware: {rps_win: "disappointed"},
    usagi: {throw: "playful", rps_win: "disappointed"},
});
const messages = {
    loading: "캐릭터를 불러오는 중입니다.",
    unavailable: "검증된 원본 ASCII 자산을 찾을 수 없습니다.",
    error: "원본 ASCII 캐릭터를 표시할 수 없습니다.",
};

function scene(state, active, interactive, cue, ambient) {
    const activity = activities.get(state.activity) ?? "idle";
    const action = state.action ?? state.emotion;
    const clip = clips.has(action) && state.actionId != null && state.actionId !== 0;
    const emotion = emotions.has(state.emotion) ? state.emotion :
        (cue ? undefined : ambientIdleMood(state, ambient)) ?? "idle";
    const mood = cue?.handEmotion || (["touch", "surprise"].includes(cue?.action) ? cue.action : activity === "idle" ? emotion : activity);
    return {
        character: state.character_id,
        generation: state.generation,
        inputEpoch: state.inputEpoch,
        theme: state.composite ? "attic" : state.theme,
        composite: state.composite === true,
        animation: state.animation === true || Boolean(cue?.handEmotion),
        presentation: state.presentation === "demo" ? "demo" : "companion",
        handEmotionId: cue?.handEmotion ? cue.id : null,
        mood,
        action: cue && clips.has(cue.action) ? cue.action : clip ? action : null,
        actionId: cue && clips.has(cue.action) ? cue.id : clip ? state.actionId : null,
        handPlacement: interactive,
        active, interactive,
    };
}

function mountPocketStage(element, {interactive = true} = {}) {
    const doc = element.ownerDocument;
    const host = doc.defaultView;
    const listeners = new AbortController();
    const {signal} = listeners;
    const shell = doc.createElement("div");
    const notice = doc.createElement("div");
    const label = doc.createElement("span");
    const retry = doc.createElement("button");
    const origin = host.location.origin;
    let state, frame, frameListeners, channel, startupTimer, touch, cue, cueTimer, diagnostics;
    let signature = "", status = "", paused = false, inView = true, occurrence = 0;
    let ambient = doc.documentElement.dataset.ambient;
    let offsetX = 0, offsetY = 0;
    let handActive = false;

    shell.className = "pocket-character-stage";
    Object.assign(shell.style, {position: "relative", width: "100%", height: "100%", overflow: "hidden"});
    Object.assign(notice.style, {
        position: "absolute", inset: "0", placeContent: "center", justifyItems: "center",
        padding: ".5rem", textAlign: "center", gap: ".4rem",
    });
    notice.setAttribute("role", "status");
    retry.type = "button";
    retry.textContent = "다시 시도";
    retry.addEventListener("click", () => replaceFrame(), {signal});
    notice.append(label, retry);
    shell.append(notice);
    element.append(shell);

    function report(next) {
        status = next;
        shell.dataset.stageStatus = next;
        notice.style.display = next === "ready" ? "none" : "grid";
        retry.hidden = next !== "unavailable" && next !== "error";
        label.textContent = messages[next] ?? "";
        if (frame) frame.style.opacity = next === "ready" ? "1" : "0";
        if (next === "ready") {
            const placement = frame.contentWindow?.pocketPiReferencePlacement;
            placement?.setActive(handActive);
            placement?.move(offsetX, offsetY);
        }
        element.dispatchEvent(new host.CustomEvent("pocket:stage-status", {bubbles: true, detail: {
            status: next, character_id: state.character_id, generation: state.generation,
            message: messages[next] ?? "",
        }}));
    }

    function clearInput() {
        touch?.abort();
        touch = null;
        host.clearTimeout(cueTimer);
        cueTimer = null;
        cue = null;
    }

    function active() {
        return !paused && inView && !doc.hidden && shell.isConnected && shell.getClientRects().length > 0;
    }

    function send() {
        if (!channel) return;
        const enabled = active();
        if (!enabled) clearInput();
        const snapshot = scene(state, enabled, interactive, cue, ambient);
        const next = JSON.stringify(snapshot);
        if (signature !== next) {
            signature = next;
            channel.postMessage({protocol, type: "state", snapshot}, origin);
        }
    }

    function retire() {
        host.clearTimeout(startupTimer);
        clearInput();
        channel?.postMessage({protocol, type: "close"}, origin);
        channel = null;
        frameListeners?.abort();
        frameListeners = null;
        frame?.remove();
        frame = null;
        signature = "";
    }

    function fail(next) {
        retire();
        report(next);
    }

    function replaceFrame() {
        if (!state || signal.aborted) return;
        retire();
        diagnostics = null;
        const instance = doc.createElement("iframe");
        frameListeners = new AbortController();
        const frameSignal = frameListeners.signal;
        frame = instance;
        instance.title = characters.get(state.character_id) + " 원본 ASCII";
        instance.dataset.character = state.character_id;
        instance.setAttribute("sandbox", "allow-scripts allow-same-origin");
        instance.tabIndex = -1;
        if (!interactive) {
            instance.setAttribute("aria-hidden", "true");
            instance.style.pointerEvents = "none";
        }
        Object.assign(instance.style, {
            display: "block", width: "100%", height: "100%", border: "0", opacity: "0",
            colorScheme: "dark", background: "transparent",
        });
        instance.addEventListener("load", () => {
            if (instance !== frame) return;
            channel = instance.contentWindow;
            signature = "";
            send();
        }, {once: true, signal: frameSignal});
        instance.addEventListener("error", () => {
            if (instance === frame) fail("error");
        }, {once: true, signal: frameSignal});
        instance.src = new URL("../../characters/" + state.character_id + "/reference-stage/index.html", import.meta.url);
        shell.prepend(instance);
        startupTimer = host.setTimeout(() => { if (instance === frame) fail("error"); }, 18000);
        report("loading");
    }

    function canPlay(handEmotion = false) {
        return status === "ready" && active() && (handEmotion || state.animation === true) &&
            handActivities.has(state.activity) &&
            !clips.has(state.action ?? state.emotion);
    }

    function play(action, handEmotion = false) {
        if (handEmotion && action !== "idle" && !emotions.has(action)) return false;
        if (!handEmotion && !clips.has(action) && !["touch", "surprise"].includes(action)) return false;
        if (!canPlay(handEmotion)) return false;
        host.clearTimeout(cueTimer);
        cue = {action, handEmotion: handEmotion ? action : null, id: "stage-" + ++occurrence};
        cueTimer = host.setTimeout(() => {
            cue = null;
            send();
        }, action === "affectionate" ? 2500 : action === "turn" ? 3100 : 1200);
        send();
        return true;
    }

    async function requestTouch() {
        if (!interactive || !canPlay()) return;
        touch?.abort();
        const pending = new AbortController();
        touch = pending;
        const {character_id, generation, inputEpoch} = state;
        try {
            const response = await host.fetch(new URL("../../api/characters/event", import.meta.url), {
                method: "POST", credentials: "same-origin", signal: pending.signal,
                headers: {"Content-Type": "application/json"},
                body: JSON.stringify({type: "touch", character_id, generation, inputEpoch}),
            });
            if (touch === pending && response.ok) play("touch");
        } catch {
            // The stage remains usable after a cancelled or failed tap.
        } finally {
            if (touch === pending) touch = null;
        }
    }

    host.addEventListener("message", event => {
        const data = event.data;
        if (!frame || event.source !== frame.contentWindow || event.origin !== origin ||
            data?.protocol !== protocol) return;
        if (data.type === "unavailable") {
            fail("unavailable");
            return;
        }
        if (data.character !== state.character_id || data.generation !== state.generation) return;
        if (data.type === "error") {
            fail("error");
        } else if (data.type === "ready") {
            host.clearTimeout(startupTimer);
            report("ready");
        } else if (data.type === "diagnostics") {
            diagnostics = data.value;
        } else if (data.type === "touch" && data.inputEpoch === state.inputEpoch) {
            void requestTouch();
        }
    }, {signal});
    host.addEventListener("pocket-pi:ambient", event => {
        const level = event.detail?.level;
        if (!isAmbientLevel(level) || ambient === level) return;
        ambient = level;
        send();
    }, {signal});
    doc.addEventListener("visibilitychange", send, {signal});
    host.addEventListener("blur", () => {
        // A tap can move focus into this iframe while its request is still in flight.
        if (frame && doc.activeElement === frame && doc.hasFocus()) return;
        touch?.abort();
        touch = null;
    }, {signal});
    host.addEventListener("pagehide", destroy, {signal});
    const observer = host.IntersectionObserver ? new host.IntersectionObserver(entries => {
        inView = entries.at(-1).isIntersecting;
        send();
    }) : null;
    observer?.observe(shell);

    function update(next) {
        if (signal.aborted || !characters.has(next?.character_id) || !Number.isSafeInteger(next.generation)) return;
        const newSession = next.session_id !== state?.session_id;
        if (state && !newSession && next.generation < state.generation) return;
        const changed = !state || newSession || state.character_id !== next.character_id ||
            state.generation !== next.generation;
        if (changed || state.inputEpoch !== next.inputEpoch || state.activity !== next.activity ||
            state.actionId !== next.actionId ||
            state.animation !== next.animation) clearInput();
        state = {...next};
        if (changed) replaceFrame();
        else send();
    }

    function destroy() {
        if (signal.aborted) return;
        retire();
        observer?.disconnect();
        listeners.abort();
        shell.remove();
    }

    return {
        update,
        pause(value) { paused = Boolean(value); send(); },
        destroy, play, rebuild: replaceFrame,
        move(x, y) {
            if (offsetX === x && offsetY === y) return;
            offsetX = x; offsetY = y;
            frame?.contentWindow?.pocketPiReferencePlacement?.move(x, y);
        },
        trackHand(value) {
            handActive = value;
            frame?.contentWindow?.pocketPiReferencePlacement?.setActive(value);
        },
        lookToward(x) {
            const art = frame?.contentDocument?.getElementById("reference-art");
            const degrees = Math.min(12, Math.max(-12, (x - .5) * 35));
            return art?.animate([
                {rotate: "y 0deg"}, {rotate: `y ${degrees}deg`}, {rotate: "y 0deg"},
            ], 540);
        },
        hit(x, y) {
            if (status !== "ready" || !active()) return null;
            const box = frame.getBoundingClientRect();
            if (x < box.left || x >= box.right || y < box.top || y >= box.bottom) return null;
            const classic = state.presentation === "demo" || (!state.composite && state.theme === "classic");
            const placement = frame.contentWindow?.pocketPiReferencePlacement;
            placement?.setActive(true);
            const result = placement?.hit(x - box.left, y - box.top, classic);
            if (!result) return null;
            const {bounds, travel} = result;
            return {bounds: offsetBox(bounds, box.left, box.top),
                travel: travel && offsetBox(travel, box.left, box.top)};
        },
        get diagnostics() { return diagnostics; },
    };
}

const deskPets = new Set(["robot", "astronaut", "sprout", "cat", "rabbit", "bear", "penguin"]);

export function mountStage(element, {interactive = true, context} = {}) {
    if (!interactive) return mountPocketStage(element, {interactive});
    const doc = element.ownerDocument;
    const host = doc.defaultView;
    const shell = doc.createElement("div");
    const deskLayer = doc.createElement("div");
    const pocketLayer = doc.createElement("div");
    shell.className = "pocket-shared-stage";
    deskLayer.className = "desk-render-layer";
    pocketLayer.className = "pocket-render-layer";
    Object.assign(shell.style, {
        position: "relative", width: "100%", height: "100%", overflow: "hidden", colorScheme: "dark",
    });
    for (const plane of [deskLayer, pocketLayer]) {
        Object.assign(plane.style, {position: "absolute", inset: "0"});
        shell.append(plane);
    }
    element.append(shell);
    const life = new AbortController();
    let state, pocket, desk, deskStatus, activeTheme, layout, replay = 0, paused = false;
    let controls = {treeMode: false, event: null, pending: false, message: ""};
    const handConfig = handConfigFrom(host.location?.search);
    let grip, releasedGrip, placement, slide, wake, glance;
    const handToggle = doc.getElementById("hand-toggle");
    let handActive = handToggle?.getAttribute("aria-pressed") === "true";

    function baseTheme() {
        if (state.theme !== "auto") return state.theme;
        return Object.hasOwn(lightingBackdrops, state.local_period) ? state.local_period : "day";
    }

    function displayId() {
        return state.stage_character ?? state.character_id;
    }

    function reportDesk(status) {
        deskStatus = status;
        if (!state || !deskPets.has(displayId())) return;
        deskLayer.dataset.stageStatus = status;
        element.dispatchEvent(new host.CustomEvent("pocket:stage-status", {bubbles: true, detail: {
            status, character_id: displayId(), generation: state.generation,
            message: status === "error" ? "Desk Mate 캐릭터를 표시할 수 없습니다." : "",
        }}));
    }

    function align() {
        const seasonal = isSeason(activeTheme) && Boolean(pocket);
        const offsetX = (placement?.x ?? 0) * shell.clientWidth;
        const offsetY = (placement?.y ?? 0) * shell.clientHeight;
        shell.dataset.scene = activeTheme || "";
        pocketLayer.toggleAttribute("data-season-seat", seasonal);
        pocketLayer.style.pointerEvents = seasonal || !pocket ? "none" : "";
        if (pocket) pocket.move(seasonal ? 0 : offsetX, seasonal ? 0 : offsetY);
        desk?.move(pocket ? 0 : offsetX, pocket ? 0 : offsetY);
        pocketLayer.style.translate = seasonal && (offsetX || offsetY) ? `${offsetX}px ${offsetY}px` : "";
        if (!seasonal) {
            Object.assign(pocketLayer.style, {inset: "0", width: "", height: "", transform: ""});
            return;
        }
        const anchor = placement?.seat ?? layout ?? companionSeat(activeTheme, 0);
        const box = fitScene(shell.clientWidth, shell.clientHeight);
        const width = anchor.width * box.scale;
        const height = width * 1152 / 1080;
        Object.assign(pocketLayer.style, {
            inset: "auto", left: box.left + anchor.x * box.scale - width / 2 + "px",
            top: box.top + anchor.y * box.scale - height + "px", width: width + "px", height: height + "px",
        });
    }

    function showControls(next) {
        controls = next;
        render();
        element.dispatchEvent(new host.CustomEvent("pocket:desk-controls", {bubbles: true, detail: next}));
    }

    function ensureDesk() {
        if (desk) return;
        desk = mountDeskExhibit(deskLayer, context ?? {getState: () => state}, {
            onControls: showControls, onStatus: reportDesk,
            onLayout(seat) { layout = seat; align(); },
        });
        desk.pause(paused);
        deskStatus = "loading";
    }

    function updateDesk(pet, theme) {
        const {activity, emotion, action, reaction, animation, theme: preference} = state;
        desk.update({pet, theme, preference, animation, replay, ...(pet ? {activity, emotion, action, reaction} : {})});
    }

    function render() {
        if (!state || life.signal.aborted) return;
        const id = displayId();
        const deskPet = deskPets.has(id);
        const background = baseTheme();
        const needsDesk = deskPet || isSeason(background) || controls.treeMode || controls.event;
        shell.style.background = lightingBackdrops[background] ?? lightingBackdrops.neutral;
        if (deskPet && pocket) {
            pocket.destroy();
            pocket = null;
        }
        if (needsDesk) {
            ensureDesk();
            updateDesk(deskPet ? id : null, background);
        } else if (desk) {
            desk.destroy();
            desk = null;
            delete deskLayer.dataset.stageStatus;
        }
        const theme = desk?.theme() || background;
        if (activeTheme !== theme) {
            layout = grip = placement = null;
            cancelHandMotion();
        }
        activeTheme = theme;
        if (characters.has(id)) {
            delete deskLayer.dataset.stageStatus;
            if (!pocket) {
                pocket = mountPocketStage(pocketLayer);
                pocket.pause(paused);
                pocket.trackHand(handActive);
            }
            pocket.update({
                ...state, character_id: id, theme,
                composite: isSeason(theme) || Object.hasOwn(lightingBackdrops, theme),
            });
        } else if (deskPet && deskLayer.dataset.stageStatus !== deskStatus) {
            reportDesk(deskStatus);
        }
        align();
    }

    function update(next) {
        if (life.signal.aborted || !Number.isSafeInteger(next?.generation)) return;
        const id = next.stage_character ?? next.character_id;
        if (!characters.has(id) && !deskPets.has(id)) return;
        if (state && state.session_id === next.session_id && next.generation < state.generation) return;
        if (state && (state.session_id !== next.session_id || state.generation !== next.generation || displayId() !== id)) {
            grip = placement = null;
            cancelHandMotion();
        } else if (!handActivities.has(next.activity)) {
            cancelHandMotion();
        }
        if (state && (state.session_id !== next.session_id || state.theme !== next.theme)) {
            controls = {...controls, treeMode: false};
        }
        state = {...next};
        render();
    }

    function deskAction(action) {
        if (!state || life.signal.aborted || paused) return false;
        if (action === "rebuild") {
            grip = null;
            if (pocket) pocket.rebuild();
            else { replay++; render(); }
            return true;
        }
        if (action === "tree-stop" && !desk) return true;
        if (!["tree-mode", "tree-event", "tree-stop", "snow-globe"].includes(action)) return false;
        ensureDesk();
        updateDesk(deskPets.has(displayId()) ? displayId() : null, baseTheme());
        return desk.action(action);
    }

    function handHit(x, y) {
        if (!state || paused || doc.hidden) return null;
        const box = shell.getBoundingClientRect();
        const tx = box.left + x * box.width, ty = box.top + y * box.height;
        return pocket ? pocket.hit(tx, ty) : desk?.hit(displayId(), tx, ty);
    }

    function handReact(kind, detail) {
        if (!state || paused || doc.hidden || !handActivities.has(state.activity)) return false;
        const key = kind === "poke" && detail?.repeated ? "repeat_poke" : kind;
        if (!Object.hasOwn(handEmotions, key)) return false;
        const id = displayId();
        const emotion = handOverrides[id]?.[key] ?? handEmotions[key];
        if (kind === "throw" && releasedGrip && Number.isFinite(detail?.vx) && Number.isFinite(detail?.vy)) {
            return slideToRest(releasedGrip, detail, emotion);
        }
        if (kind === "hand_return" && Number.isFinite(detail?.x)) {
            glance?.cancel();
            if (!host.matchMedia("(prefers-reduced-motion: reduce)").matches) glance = pocket?.lookToward(detail.x);
        }
        host.clearTimeout(wake);
        if (kind === "wave" && pocket && (["sleep", "sleeping"].includes(state.activity) ||
            state.emotion === "sleepy" || ambientIdleMood(state, doc.documentElement.dataset.ambient) === "sleepy")) {
            if (!pocket.play("idle", true)) return false;
            wake = host.setTimeout(() => pocket?.play(emotion, true), 700);
            return true;
        }
        return reactEmotion(emotion);
    }

    function reactEmotion(emotion) {
        return pocket ? pocket.play(emotion, true) : desk?.react(emotion === "affectionate" ? "pet" : emotion) ?? false;
    }

    function cancelHandMotion() {
        if (slide != null) host.cancelAnimationFrame(slide);
        slide = releasedGrip = null;
        host.clearTimeout(wake);
        glance?.cancel();
    }

    function slideToRest(bounds, {vx, vy}, emotion) {
        if (slide != null) host.cancelAnimationFrame(slide);
        releasedGrip = null;
        if (host.matchMedia("(prefers-reduced-motion: reduce)").matches) return reactEmotion(emotion);
        const start = host.performance.now(), duration = handConfig.throwSlideMs;
        const x = placement?.x ?? 0, y = placement?.y ?? 0;
        const clamp = (value, min, max) => Math.max(min, Math.min(max, value));
        const distance = duration / 3000;
        const targetX = clamp(x + vx * distance, bounds.offsetX + bounds.minX, bounds.offsetX + bounds.maxX);
        const targetY = clamp(y + vy * distance, bounds.offsetY + bounds.minY, bounds.offsetY + bounds.maxY);
        if (Math.hypot(targetX - x, targetY - y) <= handConfig.throwStopSpeed * distance) return reactEmotion(emotion);
        function step(now) {
            const progress = Math.max(0, Math.min(1, (now - start) / duration));
            const eased = 1 - (1 - progress) ** 3;
            placement = {x: x + (targetX - x) * eased, y: y + (targetY - y) * eased, seat: bounds.seat};
            align();
            if (progress < 1) slide = host.requestAnimationFrame(step);
            else {
                slide = null;
                reactEmotion(emotion);
            }
        }
        slide = host.requestAnimationFrame(step);
        return true;
    }

    function handEffect(kind, score) {
        if (!state || paused || doc.hidden || !handActivities.has(state.activity)) return;
        void host.fetch(new URL("../../api/devices/hand-effect", import.meta.url), {
            method: "POST", credentials: "same-origin", signal: life.signal,
            headers: {"Content-Type": "application/json"},
            body: JSON.stringify({kind, generation: state.generation, ...(score ? {score} : {})}),
        }).catch(() => {});
    }

    function handDrag(phase, x, y) {
        if (life.signal.aborted) return false;
        if (phase === "reset") {
            const moved = Boolean(placement);
            cancelHandMotion();
            grip = placement = null;
            if (moved) align();
            pocket?.trackHand(false);
            return moved;
        }
        if (phase === "release") {
            releasedGrip = grip;
            grip = null;
            return false;
        }
        if (!state || paused || doc.hidden || !Number.isFinite(x) || !Number.isFinite(y)) return false;
        if (phase === "grab") {
            if (grip) return true;
            cancelHandMotion();
            if (x < 0 || x > 1 || y < 0 || y > 1) return false;
            const box = shell.getBoundingClientRect();
            if (!box.width || !box.height) return false;
            const hit = handHit(x, y);
            if (!hit) {
                if (!handActive && !placement) pocket?.trackHand(false);
                return false;
            }
            const {bounds, travel = null} = hit;
            grip = {
                x, y, offsetX: placement?.x ?? 0, offsetY: placement?.y ?? 0,
                seat: placement?.seat ?? (isSeason(activeTheme) ? layout ?? companionSeat(activeTheme, 0) : null),
                minX: (Math.max(box.left, travel?.left ?? box.left) - bounds.left) / box.width,
                maxX: (Math.min(box.right, travel?.right ?? box.right) - bounds.right) / box.width,
                minY: (Math.max(box.top, travel?.top ?? box.top) - bounds.top) / box.height,
                maxY: (Math.min(box.bottom, travel?.bottom ?? box.bottom) - bounds.bottom) / box.height,
            };
            return true;
        }
        if (phase !== "drag" || !grip) return false;
        const dx = Math.max(grip.minX, Math.min(grip.maxX, x - grip.x));
        const dy = Math.max(grip.minY, Math.min(grip.maxY, y - grip.y));
        const nextX = grip.offsetX + dx, nextY = grip.offsetY + dy;
        if (nextX === (placement?.x ?? 0) && nextY === (placement?.y ?? 0)) return true;
        placement = {x: nextX, y: nextY, seat: grip.seat};
        align();
        return true;
    }

    function destroy() {
        if (life.signal.aborted) return;
        cancelHandMotion();
        life.abort();
        resize?.disconnect();
        handObserver?.disconnect();
        pocket?.destroy();
        desk?.destroy();
        shell.remove();
    }

    const resize = host.ResizeObserver ? new host.ResizeObserver(() => {
        grip = null;
        cancelHandMotion();
        align();
    }) : null;
    resize?.observe(shell);
    const handObserver = handToggle && new host.MutationObserver(() => {
        const enabled = handToggle.getAttribute("aria-pressed") === "true";
        if (handActive === enabled) return;
        handActive = enabled;
        if (enabled) pocket?.trackHand(true);
        else handDrag("reset");
    });
    handObserver?.observe(handToggle, {attributeFilter: ["aria-pressed"]});
    host.addEventListener("pagehide", destroy, {signal: life.signal});
    return {
        update, deskAction, destroy, handDrag, handHit, handReact, handEffect,
        pause(value) {
            paused = Boolean(value);
            if (paused) handDrag("reset");
            pocket?.pause(paused);
            desk?.pause(paused);
        },
        play(action) { return pocket?.play(action) ?? false; },
        get diagnostics() { return pocket?.diagnostics; },
    };
}
