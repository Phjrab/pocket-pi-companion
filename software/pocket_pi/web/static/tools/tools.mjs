import {answerArithmetic} from "./arithmetic.mjs";
import {paintDrawing} from "./drawing.mjs";

const modes = {piano: "피아노", mole: "두더지", math: "계산 두더지", quiz: "영단어 퀴즈"};
const pitches = ["도", "도♯", "레", "레♯", "미", "파", "파♯", "솔", "솔♯", "라", "라♯", "시", "높은 도"];
const face = Array.from({length: 16}, (_, i) => 4 * (3 - i % 4) + Math.floor(i / 4));
const kinds = {timer: "timer", calculator: "calculator", keypad: "keypad", games: "keypad",
    drawing: "drawing", music: "music", sensors: "sensors"};
const labels = {
    adc: "MCP3008", dht11: "DHT11", question_button: "문제 버튼", joystick_button: "조이스틱 버튼",
    keypad: "키패드", buzzer: "부저", led: "LED", oled: "OLED", bh1750: "BH1750", adxl345: "ADXL345",
    light_relative: "상대 밝기", joystick: "조이스틱", climate: "온습도",
};
const statuses = {ready: "준비됨", stale: "오래된 값", disabled: "꺼짐", unavailable: "연결 안 됨", error: "오류"};
const modeLabels = {none: "장치 꺼짐", fake: "모의 입력", replay: "기록 재생", live: "실제 장치"};
const characters = ["chiikawa", "hachiware", "usagi"];

export function mountTools(element, context) {
    const doc = element.ownerDocument;
    const host = doc.defaultView;
    const lifetime = new AbortController();
    const client = host.crypto?.randomUUID?.() ?? Math.random().toString(36).slice(2);
    const view = doc.createElement("div");
    const stylesheet = doc.createElement("link");
    stylesheet.rel = "stylesheet";
    stylesheet.href = new URL("./tools.css", import.meta.url).href;
    view.className = "pocket-tools";
    view.innerHTML = `
        <section data-view="timer" hidden>
            <div class="tool-fields"><label>분 <input type="number" min="0" max="999" value="5" data-minutes></label>
            <label>초 <input type="number" min="0" max="59" value="0" data-seconds></label></div>
            <output data-time aria-label="남은 시간">05:00</output>
            <div class="tool-fields">
                <button type="button" class="desk-button desk-primary" data-timer-start>시작</button>
                <button type="button" class="desk-button" data-timer-reset>초기화</button>
            </div>
            <p role="status" data-timer-info></p>
        </section>
        <section data-view="calculator" hidden>
            <form data-calculator>
                <label for="pocket-tool-expression">수식</label>
                <input id="pocket-tool-expression" name="expression" maxlength="100" placeholder="(12 + 8) × 3" autocomplete="off">
                <button class="desk-button desk-primary" type="submit">계산</button>
            </form>
            <output data-answer role="status"></output>
        </section>
        <section data-view="keypad" hidden>
            <div class="tool-fields" aria-label="키패드 모드">
                ${Object.entries(modes).map(([mode, label]) =>
        `<button type="button" class="desk-button" data-mode="${mode}" aria-pressed="false">${label}</button>`).join("")}
            </div>
            <div class="tool-piano-stage" data-stage hidden></div>
            <div class="tool-fields" data-piano-controls hidden>
                <label>연주 방식 <select data-voice>
                    <option value="single">단음</option><option value="chord">화음</option>
                    <option value="arpeggio">아르페지오</option>
                </select></label>
                <button type="button" class="desk-button" data-press="13" aria-label="한 옥타브 내리기">−</button>
                <output data-octave>C4</output>
                <button type="button" class="desk-button" data-press="14" aria-label="한 옥타브 올리기">+</button>
            </div>
            <p data-question></p>
            <div class="tool-keys" data-keys></div>
            <p data-score></p>
            <button type="button" class="desk-button" data-retry hidden>틀린 단어 다시 풀기</button>
            <p role="status" data-key-feedback></p>
        </section>
        <section data-view="drawing" hidden>
            <canvas width="384" height="192" aria-label="선택한 그림 미리보기"></canvas>
            <div class="tool-fields">
                <label>그림 <select data-drawing>
                    <option value="cat">고양이</option><option value="strawberry">딸기</option>
                    <option value="mackerel">고등어</option><option value="rocket">로켓</option>
                </select></label>
                <button type="button" class="desk-button desk-primary" data-draw>그리기</button>
            </div>
            <p role="status" data-drawing-info></p>
        </section>
        <section data-view="music" hidden>
            <div class="tool-fields">
                <label>곡 <select data-song>
                    <option value="twinkle-trio">반짝반짝 작은 별</option><option value="airplane-song">떴다 떴다 비행기</option>
                    <option value="carol">징글벨</option><option value="classical">환희의 송가</option>
                    <option value="tree">겨울 트리</option>
                </select></label>
                <button type="button" class="desk-button desk-primary" data-music>재생</button>
                <button type="button" class="desk-button" data-stop>정지</button>
            </div>
            <p role="status" data-music-info></p>
        </section>
        <section data-view="sensors" hidden>
            <p data-device-mode></p>
            <dl class="tool-readings" data-readings></dl>
            <button type="button" class="desk-button" data-led disabled>LED 시험</button>
            <p role="status" data-sensor-info></p>
        </section>
        <p class="tool-error" role="status" data-error hidden></p>`;
    element.append(stylesheet, view);
    const find = selector => view.querySelector(selector);
    const by = name => find(`[data-${name}]`);
    const on = (node, name, run) => node.addEventListener(name, run, {signal: lifetime.signal});
    let active, panelAbort, stage, device, cursor, pollTimer, pollAbort;
    let consoleState, keyLayout, pending = Promise.resolve(), pendingKeys = 0, playbackId, later;
    let audio, preview = new Set(), musicEnds = 0;
    let deadline = 0, remaining = null, timerHandle;

    function error(message = "") {
        by("error").textContent = message;
        by("error").hidden = !message;
    }

    async function endpoint(path, {data, signal, keepalive = false} = {}) {
        const options = {cache: "no-store", signal, keepalive};
        if (data) Object.assign(options, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(data)});
        const response = await host.fetch(`/api/devices/${path}`, options);
        const result = await response.json().catch(() => null);
        if (!response.ok || !result) throw new Error(result?.error || "도구 연결을 확인해 주세요.");
        return result;
    }

    function stopPreview() {
        for (const oscillator of preview) {
            try { oscillator.stop(); } catch { /* already stopped */ }
        }
        preview.clear();
        musicEnds = 0;
    }

    function unlockAudio() {
        if (!host.AudioContext) return;
        audio ??= new host.AudioContext();
        void audio.resume().catch(() => {});
    }

    function tone(midi, start, duration) {
        if (!audio || audio.state !== "running" || !midi) return;
        const oscillator = audio.createOscillator();
        const gain = audio.createGain();
        oscillator.frequency.value = 440 * 2 ** ((midi - 69) / 12);
        gain.gain.setValueAtTime(.035, start);
        gain.gain.exponentialRampToValueAtTime(.0001, start + duration);
        oscillator.connect(gain).connect(audio.destination);
        preview.add(oscillator);
        oscillator.onended = () => {
            oscillator.disconnect();
            gain.disconnect();
            preview.delete(oscillator);
        };
        oscillator.start(start);
        oscillator.stop(start + duration);
    }

    function piano(key, result) {
        if (!audio || audio.currentTime < musicEnds) return;
        const midi = 60 + key + result.octave * 12;
        const notes = result.voice === "single" ? [midi] : [midi, midi - 12, midi + 7];
        notes.forEach((note, index) => tone(note, audio.currentTime + (result.voice === "arpeggio" ? index * .1 : 0), .18));
    }

    function renderKeypad(next, {play = false} = {}) {
        const before = consoleState;
        if (before?.session === next.session && before.sequence > next.sequence) return;
        consoleState = next;
        if (kinds[active] !== "keypad") return;
        const isPiano = next.mode === "piano";
        by("piano-controls").hidden = !isPiano;
        by("stage").hidden = !isPiano;
        if (isPiano && !stage) stage = context.mountStage?.(by("stage"), {interactive: false});
        if (stage) {
            stage.pause(!isPiano || doc.hidden);
            if (isPiano) stage.update(context.getState());
        }
        for (const control of view.querySelectorAll("[data-mode]")) {
            control.setAttribute("aria-pressed", String(control.dataset.mode === next.mode));
        }
        by("voice").value = next.voice;
        by("octave").value = `C${4 + next.octave}`;
        by("retry").hidden = !next.retry;
        by("question").textContent = isPiano ? "" : next.question ?? "불이 들어온 칸을 누르세요.";
        by("score").textContent = isPiano ? "" : `${next.score}점 · ${next.combo}콤보`;
        by("key-feedback").textContent = next.feedback;
        const items = isPiano ? pitches : next.mode === "mole" ? face.map((_, i) => i + 1) : next.choices;
        const layout = JSON.stringify([next.mode, items]);
        const keys = by("keys");
        if (layout !== keyLayout) {
            keys.dataset.mode = next.mode;
            keys.setAttribute("aria-label", modes[next.mode]);
            keys.replaceChildren(...(items.length === 16 ? face : items.map((_, i) => i)).map(key => {
                const button = doc.createElement("button");
                button.type = "button";
                button.className = "desk-button";
                button.dataset.press = key;
                button.textContent = items[key];
                return button;
            }));
            keyLayout = layout;
        }
        const novel = before?.session === next.session && before.sequence < next.sequence;
        if (novel) {
            clearTimeout(later);
            for (const key of keys.children) key.toggleAttribute("data-hit", Number(key.dataset.press) === next.key);
            later = setTimeout(() => {
                for (const key of keys.children) key.removeAttribute("data-hit");
            }, 260);
        }
        for (const key of keys.children) key.toggleAttribute("data-target", Number(key.dataset.press) === next.target);
        if (novel && isPiano) {
            const notes = next.pianoEvents.filter(event => event.sequence > before.sequence);
            if (notes.length) stage?.play?.("hop");
            if (play && device?.hardware.buzzer.state !== "ready") {
                for (const note of notes) piano(note.key, next);
            }
        }
    }

    function readingValue(record) {
        const data = record.data;
        if (!data) return "";
        const format = new Intl.NumberFormat("ko-KR", {maximumFractionDigits: 1});
        const value = (number, unit) => typeof number === "number" ? format.format(number) + unit : "—";
        switch (record.type) {
        case "light_relative": return value(data.percent, "%");
        case "light": return value(data.lux, " lx");
        case "tilt": return value(data.degrees, "°");
        case "climate": return `${value(data.temperature_c, " °C")} · ${value(data.humidity_percent, "%")}`;
        case "button": return data.pressed ? "눌림" : "해제";
        case "touch": return data.active ? "접촉" : "해제";
        case "joystick": return `X ${value(data.x, "")} · Y ${value(data.y, "")}`;
        case "keypad": return data.keys === null ? "겹침 감지" : data.keys.length ? data.keys.map(key => "S" + (key + 1)).join(", ") : "해제";
        case "acceleration": return [data.ax_g, data.ay_g, data.az_g].map(n => value(n, " g")).join(" · ");
        default: return "";
        }
    }

    function renderSensors(result) {
        by("device-mode").textContent = modeLabels[result.mode] ?? "장치 모드 확인 필요";
        const items = {...result.hardware, ...result.readings};
        const entries = Object.entries(items).filter(([, record]) => record.state !== "disabled");
        by("readings").replaceChildren(...entries.flatMap(([name, record]) => {
            const title = doc.createElement("dt");
            const definition = doc.createElement("dd");
            const sample = readingValue(record);
            title.textContent = labels[name] ?? name;
            const details = [statuses[record.state], sample];
            if (record.age_ms !== undefined) details.push(`${(record.age_ms / 1000).toFixed(1)}초 전`);
            if (record.source === "replay") details.push("재생");
            if (record.reason && record.state !== "stale") details.push(record.reason);
            definition.textContent = details.filter(Boolean).join(" · ");
            return [title, definition];
        }));
        if (!entries.length) {
            const title = doc.createElement("dt");
            title.textContent = "표시할 장치가 없어요.";
            by("readings").append(title);
        }
        by("led").disabled = result.hardware.led.state !== "ready";
    }

    async function characterStep(step, state) {
        if (!characters.includes(state.character_id) || state.activity !== "idle") return;
        const index = (characters.indexOf(state.character_id) + step + characters.length) % characters.length;
        const options = {method: "POST", headers: {"Content-Type": "application/json"},
            body: JSON.stringify({character_id: characters[index]})};
        const response = await host.fetch("/api/state", options);
        if (response.ok) await context.refresh();
    }

    async function poll() {
        if (lifetime.signal.aborted) return;
        const state = context.getState();
        if (!doc.hidden && state) {
            const controller = new AbortController();
            pollAbort = controller;
            try {
                const params = new URLSearchParams({foreground: "1", client});
                if (cursor !== undefined) params.set("since", cursor);
                const result = await endpoint(`status?${params}`, {
                    signal: AbortSignal.any([controller.signal, AbortSignal.timeout(2500)]),
                });
                const latest = context.getState();
                if (controller.signal.aborted || latest?.session_id !== state.session_id ||
                    latest?.generation !== state.generation) return;
                device = result;
                cursor = result.cursor;
                if (!pendingKeys) renderKeypad(result.keypad, {play: Boolean(result.owns_input)});
                if (active === "sensors") renderSensors(result);
                if (active === "music" && result.output_feedback) by("music-info").textContent = result.output_feedback;
                if (active && result.error) error(result.error);
                for (const event of result.events) {
                    if (event.type === "open-study") host.dispatchEvent(new host.CustomEvent("pocket-pi:open-study"));
                    if (event.type === "character-step") {
                        await characterStep(event.value, latest);
                        break;
                    }
                    if (event.type === "keypad" && kinds[active] !== "keypad") {
                        host.dispatchEvent(new host.CustomEvent("pocket-pi:open-keypad", {detail: {mode: event.value}}));
                    }
                }
            } catch {
                if (active && !controller.signal.aborted) error("장치 상태를 불러오지 못했어요.");
            } finally {
                pollAbort = null;
                if (!lifetime.signal.aborted) pollTimer = setTimeout(poll, active ? 180 : 350);
            }
            return;
        }
        pollTimer = setTimeout(poll, 350);
    }

    function send(path, data, apply) {
        const state = context.getState();
        const panel = panelAbort;
        if (!state || !panel) return Promise.resolve();
        pending = pending.then(async () => {
            if (panel.signal.aborted) return;
            try {
                const result = await endpoint(path, {data: {...data, generation: state.generation},
                    signal: AbortSignal.any([panel.signal, AbortSignal.timeout(3500)])});
                if (panel.signal.aborted || state.generation !== context.getState()?.generation) return;
                error();
                apply?.(result);
            } catch (cause) {
                if (!panel.signal.aborted) error(cause.message);
            }
        });
        return pending;
    }

    function keyAction(data) {
        pendingKeys++;
        return send("keypad", data, result => renderKeypad(result, {play: true})).finally(() => pendingKeys--);
    }

    function timerSetting() {
        const min = by("minutes"), sec = by("seconds");
        if (!min.checkValidity() || !sec.checkValidity()) return null;
        return (Number(min.value) * 60 + Number(sec.value)) * 1000;
    }

    function renderTimer() {
        const now = Date.now();
        if (deadline && now >= deadline) {
            deadline = 0;
            remaining = 0;
            clearInterval(timerHandle);
            by("timer-info").textContent = "시간이 됐어요.";
            if (audio) [76, 79, 84].forEach((note, index) => tone(note, audio.currentTime + index * .15, .15));
        }
        const seconds = Math.ceil((deadline ? deadline - now : remaining ?? timerSetting() ?? 0) / 1000);
        by("time").textContent = `${String(Math.floor(seconds / 60)).padStart(2, "0")}:${String(seconds % 60).padStart(2, "0")}`;
        by("timer-start").textContent = deadline ? "일시정지" : remaining > 0 ? "계속" : "시작";
        by("minutes").disabled = by("seconds").disabled = Boolean(deadline);
    }

    on(by("timer-start"), "click", () => {
        if (deadline) {
            remaining = Math.max(0, deadline - Date.now());
            deadline = 0;
            clearInterval(timerHandle);
        } else {
            const duration = remaining || timerSetting();
            if (!duration) {
                by("timer-info").textContent = "시간을 입력해 주세요.";
                return;
            }
            unlockAudio();
            deadline = Date.now() + duration;
            timerHandle = setInterval(renderTimer, 120);
            by("timer-info").textContent = "";
        }
        renderTimer();
    });
    on(by("timer-reset"), "click", () => {
        clearInterval(timerHandle);
        deadline = 0;
        remaining = null;
        by("timer-info").textContent = "";
        renderTimer();
    });
    for (const name of ["minutes", "seconds"]) on(by(name), "input", () => {
        remaining = null;
        renderTimer();
    });
    on(by("calculator"), "submit", event => {
        event.preventDefault();
        const field = by("calculator").elements.expression;
        const text = field.value.normalize("NFKC").trim();
        by("answer").textContent = /^\d+(?:\.\d+)?$/.test(text) ? text :
            answerArithmetic(text) ?? "수식을 확인해 주세요.";
    });
    on(find("[data-view=keypad]"), "click", event => {
        const button = event.target.closest("button");
        if (!button) return;
        if (button.dataset.press !== undefined) {
            if (consoleState?.mode === "piano") unlockAudio();
            void keyAction({key: Number(button.dataset.press)});
        } else if (button.dataset.mode) void keyAction({mode: button.dataset.mode});
        else if (button === by("retry")) void keyAction({retry: true});
    });
    on(by("voice"), "change", () => void keyAction({voice: by("voice").value}));
    on(by("draw"), "click", () => {
        const preset = by("drawing").value;
        void send("drawing", {preset}, result => {
            paintDrawing(find("canvas"), result.geometry, preset);
            by("drawing-info").textContent = result.oled ? "OLED 표시 요청 · 화면 미리보기" : "화면 미리보기";
        });
    });
    on(by("music"), "click", () => {
        unlockAudio();
        stopPreview();
        playbackId = host.crypto?.randomUUID?.() ?? Math.random().toString(36).slice(2);
        void send("music", {preset: by("song").value, playback_id: playbackId}, result => {
            if (!result.buzzer && audio?.state === "running") {
                let at = audio.currentTime;
                for (const [pitch, duration] of result.notes) {
                    tone(pitch, at, duration * .00085);
                    at += duration / 1000;
                }
                musicEnds = at;
            }
            by("music-info").textContent = `${result.label} · ${result.buzzer ? "부저" : "브라우저 미리듣기"}`;
        });
    });
    on(by("stop"), "click", () => {
        stopPreview();
        void send("stop", {playback_id: playbackId}, () => {
            by("music-info").textContent = "재생을 멈췄어요.";
            playbackId = null;
        });
    });
    on(by("led"), "click", () => void send("led", {}, result => {
        by("sensor-info").textContent = `${result.seconds}초 동안 LED를 켭니다.`;
    }));
    on(doc, "visibilitychange", () => {
        stage?.pause(doc.hidden || consoleState?.mode !== "piano");
        if (doc.hidden) pollAbort?.abort();
    });

    function close() {
        if (active === "music" && playbackId) {
            const state = context.getState();
            if (state) void endpoint("stop", {data: {generation: state.generation, playback_id: playbackId},
                keepalive: true, signal: AbortSignal.timeout(1500)}).catch(() => {});
        }
        playbackId = null;
        if (active === "music" || kinds[active] === "keypad") stopPreview();
        panelAbort?.abort();
        panelAbort = null;
        stage?.destroy();
        stage = null;
        clearTimeout(later);
        active = null;
        for (const section of view.querySelectorAll("[data-view]")) section.hidden = true;
        error();
    }

    async function open(tool = "keypad") {
        if (!Object.hasOwn(kinds, tool) || lifetime.signal.aborted) return;
        close();
        active = tool;
        panelAbort = new AbortController();
        find(`[data-view=${kinds[tool]}]`).hidden = false;
        if (tool === "timer") renderTimer();
        if (tool === "sensors" && device) renderSensors(device);
        if (kinds[tool] === "keypad") {
            if (consoleState) renderKeypad(consoleState);
            if (tool === "games" && consoleState?.mode !== "mole") await keyAction({mode: "mole"});
        }
    }

    function destroy() {
        close();
        lifetime.abort();
        pollAbort?.abort();
        clearTimeout(pollTimer);
        clearInterval(timerHandle);
        stopPreview();
        if (audio) void audio.close().catch(() => {});
        view.remove();
        stylesheet.remove();
    }
    void poll();
    return {open, close, destroy};
}
