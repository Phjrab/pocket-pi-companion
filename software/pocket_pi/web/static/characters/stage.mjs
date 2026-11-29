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
const messages = {
    loading: "캐릭터를 불러오는 중입니다.",
    unavailable: "검증된 원본 ASCII 자산을 찾을 수 없습니다.",
    error: "원본 ASCII 캐릭터를 표시할 수 없습니다.",
};

function scene(state, active, interactive, cue) {
    const activity = activities.get(state.activity) ?? "idle";
    const action = state.action ?? state.emotion;
    const clip = clips.has(action) && state.actionId != null && state.actionId !== 0;
    const emotion = emotions.has(state.emotion) ? state.emotion : "idle";
    return {
        character: state.character_id,
        generation: state.generation,
        inputEpoch: state.inputEpoch,
        theme: state.theme,
        animation: state.animation === true,
        presentation: state.presentation === "demo" ? "demo" : "companion",
        mood: cue?.action === "touch" ? "touch" : activity === "idle" ? emotion : activity,
        action: cue && clips.has(cue.action) ? cue.action : clip ? action : null,
        actionId: cue && clips.has(cue.action) ? cue.id : clip ? state.actionId : null,
        active, interactive,
    };
}

export function mountStage(element, {interactive = true} = {}) {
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
        const snapshot = scene(state, enabled, interactive, cue);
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

    function canPlay() {
        return status === "ready" && active() && state.animation === true &&
            ["idle", "sleep", "sleeping", "touch"].includes(state.activity) &&
            !clips.has(state.action ?? state.emotion);
    }

    function play(action) {
        if ((!clips.has(action) && action !== "touch") || !canPlay()) return false;
        host.clearTimeout(cueTimer);
        cue = {action, id: "stage-" + ++occurrence};
        cueTimer = host.setTimeout(() => {
            cue = null;
            send();
        }, action === "turn" ? 3100 : 1200);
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
    doc.addEventListener("visibilitychange", send, {signal});
    host.addEventListener("blur", () => {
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
        destroy, play,
        get diagnostics() { return diagnostics; },
    };
}
