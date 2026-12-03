import {exhibitScore, scheduleNotes} from "./exhibit-audio.mjs";
import {isSeason} from "./season-layout.mjs";
import {isAmbientLevel} from "./ambient-visuals.mjs";
import {offsetBox} from "./placement-geometry.mjs";

const protocol = "pocket-pi-desk-mate-exhibit";

export function mountDeskExhibit(element, context, {onControls, onLayout, onStatus} = {}) {
    const document = element.ownerDocument;
    const host = document.defaultView;
    const listeners = new AbortController();
    const {signal} = listeners;
    const frame = document.createElement("iframe");
    let paused = false, inView = true, loaded = false, treeMode = false;
    let state, playback, audio, message = "", lastState = "", started = 0;
    let offsetX = 0, offsetY = 0;
    let ambient = document.documentElement.dataset.ambient;
    if (!isAmbientLevel(ambient)) ambient = null;
    frame.title = "Desk Mate 무대";
    frame.tabIndex = -1;
    frame.setAttribute("sandbox", "allow-scripts allow-same-origin");
    Object.assign(frame.style, {
        display: "block", width: "100%", height: "100%", border: "0",
        colorScheme: "dark", background: "transparent",
    });

    const clock = () => host.performance.timeOrigin + host.performance.now();
    const visible = () => !paused && inView && !document.hidden && frame.getClientRects().length > 0;
    const theme = () => playback?.ready ? (playback.scene === "tree" ? "evergreen" : "tree") :
        treeMode ? "evergreen" : state?.theme;

    function sendAmbient() {
        if (loaded) frame.contentWindow?.postMessage({protocol, type: "ambient", level: ambient}, host.location.origin);
    }

    function sync() {
        if (!loaded || !state || signal.aborted) return;
        const snapshot = {
            ...state, theme: theme(), active: visible(),
            started: playback?.startAt ?? started, starAt: playback?.starAt ?? null,
            event: Boolean(playback?.ready),
        };
        const signature = JSON.stringify(snapshot);
        if (signature === lastState) return;
        lastState = signature;
        frame.contentWindow?.postMessage({protocol, state: snapshot}, host.location.origin);
    }

    function report() {
        sync();
        onControls?.({treeMode, event: playback?.scene ?? null, pending: Boolean(playback && !playback.ready), message});
    }

    async function deviceCommand(path, data, options) {
        const response = await host.fetch(new URL("../../api/devices/" + path, import.meta.url), {
            method: "POST", headers: {"Content-Type": "application/json"},
            body: JSON.stringify(data), ...options,
        });
        const result = await response.json();
        if (!response.ok) throw new DeviceRejected(result.error || "장치 연결을 확인해 주세요.");
        return result;
    }

    function stopDevice(current) {
        if (!current?.command) return;
        current.controller.abort();
        void deviceCommand("stop", {target: "tree", ...current.command}, {
            keepalive: true, signal: AbortSignal.timeout(3500),
        }).catch(() => {});
    }

    function finish(messageText = "", stopOutput = true) {
        if (!playback) return;
        const previous = playback;
        playback = null;
        if (stopOutput) stopDevice(previous);
        host.clearTimeout(previous.timer);
        for (const node of previous.nodes) {
            try { node.stop(); } catch { /* Already ended. */ }
        }
        message = messageText;
        report();
    }

    async function play(scene) {
        if (playback || !visible()) return false;
        const current = {scene, nodes: []};
        playback = current;
        message = "";
        report();
        let audioReady;
        if (host.AudioContext) {
            try {
                audio ??= new host.AudioContext();
                audioReady = audio.resume().catch(() => {});
            } catch { /* A browser can present the scene without audio. */ }
        }
        try {
            let device;
            const generation = context?.getState?.()?.generation;
            if (scene === "tree" && Number.isSafeInteger(generation)) {
                current.controller = new AbortController();
                current.command = {generation, playback_id: "exhibit-" + host.crypto.randomUUID()};
                const signal = AbortSignal.any([current.controller.signal, AbortSignal.timeout(3500)]);
                device = await deviceCommand("music", {preset: "tree", ...current.command}, {signal});
            }
            if (playback !== current) return true;
            const score = exhibitScore(scene, device);
            current.startAt = clock() + 30;
            current.starAt = score.starAt === null ? null : current.startAt + score.starAt * 1000;
            current.ready = true;
            if (!device?.buzzer && audioReady) {
                void audioReady.then(() => {
                    if (playback !== current || audio.state !== "running") return;
                    const startAt = audio.currentTime + Math.max(.005, (current.startAt - clock()) / 1000);
                    current.nodes = scheduleNotes(audio, score.notes, startAt);
                    if (score.chime.length) current.nodes.push(...scheduleNotes(audio, score.chime, startAt + score.starAt));
                }).catch(() => {});
            }
            current.timer = host.setTimeout(() => finish(), score.duration * 1000 + 30);
            message = device?.oled ? "OLED에도 표시 중입니다." : "";
            report();
            return true;
        } catch (error) {
            if (playback !== current) return true;
            finish(error.message || "트리 이벤트를 시작할 수 없어요.", !(error instanceof DeviceRejected));
            return false;
        }
    }

    function update(next) {
        if (next.preference !== state?.preference) treeMode = false;
        if (next.theme !== state?.theme) started = clock();
        state = next;
        frame.dataset.character = next.pet || "";
        frame.toggleAttribute("aria-hidden", !next.pet);
        sync();
    }

    function action(name) {
        if (signal.aborted) return false;
        if (name === "tree-mode") {
            treeMode = !treeMode;
            started = clock();
            message = "";
            report();
            return true;
        }
        if (name === "tree-stop") {
            finish("이벤트를 중단했습니다.");
            return true;
        }
        if (name === "tree-event" || name === "snow-globe") return play(name === "tree-event" ? "tree" : "snow");
        return false;
    }

    function applyVisibility() {
        if (!visible()) finish();
        sync();
    }

    function destroy() {
        if (signal.aborted) return;
        paused = true;
        listeners.abort();
        if (playback) {
            const previous = playback;
            playback = null;
            stopDevice(previous);
            host.clearTimeout(previous.timer);
        }
        if (audio) void audio.close().catch(() => {});
        observer?.disconnect();
        frame.remove();
    }

    const observer = host.IntersectionObserver ? new host.IntersectionObserver(entries => {
        inView = entries.at(-1).isIntersecting;
        applyVisibility();
    }) : null;
    frame.addEventListener("load", () => { loaded = true; sendAmbient(); sync(); }, {signal});
    host.addEventListener("pocket-pi:ambient", event => {
        const level = event.detail?.level;
        if (!isAmbientLevel(level) || ambient === level) return;
        ambient = level;
        sendAmbient();
    }, {signal});
    host.addEventListener("message", event => {
        const data = event.data;
        if (event.source !== frame.contentWindow || event.origin !== host.location.origin ||
            data?.protocol !== protocol) return;
        if (data.type === "layout" && data.theme === theme() && isSeason(data.theme)) onLayout?.(data.seat);
        if (data.type === "ready" || data.type === "error") {
            if (data.type === "ready") frame.contentWindow.pocketPiExhibitPlacement?.move(offsetX, offsetY);
            onStatus?.(data.type);
        }
    }, {signal});
    document.addEventListener("visibilitychange", applyVisibility, {signal});
    host.addEventListener("pagehide", destroy, {signal});
    frame.src = new URL("../../desk-mate-exhibit/index.html", import.meta.url);
    element.append(frame);
    observer?.observe(frame);

    return {
        update, action, destroy, theme,
        react(kind) {
            if (!visible() || !state?.pet || state.activity !== "idle") return false;
            const pet = frame.contentDocument?.querySelector("#companion:not([hidden]), #text-art:not([hidden])");
            if (!pet) return false;
            const frames = kind === "pet"
                ? [{rotate: "0deg"}, {rotate: "-4deg"}, {rotate: "3deg"}, {rotate: "0deg"}]
                : [{translate: "0 0"}, {translate: "0 -5%"}, {translate: "0 1%"}, {translate: "0 0"}];
            pet.animate(frames, {duration: kind === "pet" ? 600 : 390, easing: "ease-out"});
            return true;
        },
        move(x, y) {
            if (offsetX === x && offsetY === y) return;
            offsetX = x; offsetY = y;
            frame.contentWindow?.pocketPiExhibitPlacement?.move(x, y);
        },
        hit(pet, x, y) {
            if (!visible() || state?.pet !== pet) return null;
            const frameBox = frame.getBoundingClientRect();
            const bounds = frame.contentWindow?.pocketPiExhibitPlacement?.hit(pet, x - frameBox.left, y - frameBox.top);
            return bounds ? {bounds: offsetBox(bounds, frameBox.left, frameBox.top)} : null;
        },
        pause(value) { paused = Boolean(value); applyVisibility(); },
    };
}

class DeviceRejected extends Error {}
