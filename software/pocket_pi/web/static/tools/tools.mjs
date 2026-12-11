import {mountAscii, parseAsciiStage} from "./ascii-stage.mjs";
import {answerArithmetic} from "./arithmetic.mjs";
import {paintDrawing} from "./drawing.mjs";
import {clockText, lightMode, lightPercent} from "./focus-sensors.mjs";
import {lightBandLabel} from "../ui/ambient.mjs";
import {fillPreview, maxScoreBytes, noteIndex, noteStarts, parseScore, shapePreviewGain} from "./music-stage.mjs";

const modes = {piano: "피아노", mole: "두더지", math: "계산 두더지", quiz: "영단어 퀴즈"};
const pitches = ["도", "도♯", "레", "레♯", "미", "파", "파♯", "솔", "솔♯", "라", "라♯", "시", "높은 도"];
const face = Array.from({length: 16}, (_, i) => 4 * (3 - i % 4) + Math.floor(i / 4));
const kinds = {timer: "timer", focus: "timer", calculator: "calculator", keypad: "keypad", piano: "keypad", games: "keypad",
    oled: "oled", drawing: "drawing", music: "music", sensors: "sensors", lighting: "sensors"};
const labels = {
    adc: "MCP3008", dht11: "DHT11", question_button: "문제 버튼", joystick_button: "조이스틱 버튼",
    keypad: "키패드", buzzer: "부저", led: "LED", oled: "OLED", bh1750: "BH1750", adxl345: "ADXL345",
    light_relative: "상대 밝기", joystick: "조이스틱", climate: "온습도",
};
const statuses = {ready: "준비됨", stale: "오래된 값", disabled: "꺼짐", unavailable: "연결 안 됨", error: "오류"};
const modeLabels = {none: "장치 꺼짐", fake: "모의 입력", replay: "기록 재생", live: "실제 장치"};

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
            <div class="tool-timing">
                <output data-focus-time aria-label="집중 경과 시간">00:00:00</output>
                <div class="tool-fields">
                    <button type="button" class="desk-button desk-primary" data-focus-start>공부 시작</button>
                    <button type="button" class="desk-button" data-focus-reset>초기화</button>
                </div>
            </div>
            <details class="tool-timing" data-countdown open>
            <summary>카운트다운</summary>
            <div class="tool-fields"><label>분 <input type="number" min="0" max="999" value="5" data-minutes></label>
            <label>초 <input type="number" min="0" max="59" value="0" data-seconds></label></div>
            <output data-time aria-label="남은 시간">05:00</output>
            <div class="tool-fields">
                <button type="button" class="desk-button desk-primary" data-timer-start>시작</button>
                <button type="button" class="desk-button" data-timer-reset>초기화</button>
            </div>
            <p role="status" data-timer-info></p>
            </details>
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
            <details data-matrix-layout hidden>
                <summary>물리 키패드 배치</summary>
                <div class="tool-keys" data-matrix></div>
            </details>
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
                <label>표시 <select data-drawing-display>
                    <option value="web">화면 미리보기</option><option value="both" disabled>화면 및 OLED</option>
                </select></label>
                <button type="button" class="desk-button desk-primary" data-draw>그리기</button>
                <button type="button" class="desk-button" data-clear-draw disabled>OLED 화면 지우기</button>
            </div>
            <p role="status" data-drawing-info></p>
        </section>
        <section data-view="music" hidden>
            <div class="tool-fields">
                <label>곡 <select data-song>
                    <option value="twinkle-trio">반짝반짝 작은 별</option><option value="airplane-song">떴다 떴다 비행기</option>
                    <option value="carol">징글벨</option><option value="classical">환희의 송가</option>
                    <option value="tree">겨울 트리</option>
                    <option value="mini-stage-demo">미니 무대 데모 (오리지널)</option>
                    <option value="custom">나만의 멜로디</option>
                    <option value="score">내 곡 파일 (JSON)</option>
                </select></label>
                <button type="button" class="desk-button desk-primary" data-music>재생</button>
                <button type="button" class="desk-button" data-stop>정지</button>
            </div>
            <label data-custom-notes hidden>음표 (MIDI:길이 ms)
                <input data-melody maxlength="240" value="60:240 64:240 67:240 72:480" spellcheck="false">
            </label>
            <div data-score-file-panel hidden>
                <label for="music-score-file">내 곡 파일</label>
                <input id="music-score-file" type="file" accept=".json,application/json" data-music-score>
                <p class="music-score-help">사용 권한이 있는 데이터만 선택하세요. 제목과 음표를 담은 JSON 파일을 사용하며, 0은 쉼표입니다.</p>
            </div>
            <p role="status" data-music-info></p>
        </section>
        <section data-view="oled" hidden>
            <label>OLED 대기 화면
                <select data-oled-choice disabled>
                    <option value="follow">메인 화면 캐릭터 따라가기</option>
                    <option value="climate">온도 · 습도</option>
                    <option value="chiikawa">치이카와</option>
                    <option value="usagi">우사기</option>
                    <option value="hachiware">하치와레</option>
                </select>
            </label>
            <p data-oled-status role="status"></p>
        </section>
        <section data-view="sensors" hidden>
            <p data-device-mode></p>
            <dl class="tool-readings" data-readings></dl>
            <details class="tool-calibration" data-calibration>
                <summary>조명 보정</summary>
                <form data-light-form>
                    <div class="tool-fields">
                        <label>어두울 때 ADC <input type="number" min="0" max="1023" step="1" required value="0" data-light-dark></label>
                        <label>밝을 때 ADC <input type="number" min="0" max="1023" step="1" required value="1023" data-light-bright></label>
                    </div>
                    <div class="tool-fields">
                        <button type="submit" class="desk-button desk-primary" data-light-apply>보정 적용</button>
                        <button type="button" class="desk-button" data-light-reset>기본값</button>
                    </div>
                    <output data-light-status role="status"></output>
                </form>
                <p data-light-scope>LDR 상대 밝기 표시를 조정합니다.</p>
            </details>
            <details class="tool-calibration" data-sensor-demo hidden>
                <summary>데모 센서 조절</summary>
                <label>밝기 <input type="range" min="0" max="100" value="64" data-demo-light>
                    <output data-demo-light-value>64%</output></label>
                <label>온도 <input type="range" min="12" max="38" value="23" data-demo-temp>
                    <output data-demo-temp-value>23 °C</output></label>
                <label>습도 <input type="range" min="20" max="85" value="50" data-demo-humidity>
                    <output data-demo-humidity-value>50%</output></label>
            </details>
            <button type="button" class="desk-button" data-led disabled>LED 시험</button>
            <p role="status" data-sensor-info></p>
        </section>
        <p class="tool-error" role="status" data-error hidden></p>`;
    element.append(stylesheet, view);
    const find = selector => view.querySelector(selector);
    const mainMusic = doc.getElementById("main-music");
    const by = name => find(`[data-${name}]`) ?? mainMusic.querySelector(`[data-${name}]`);
    const on = (node, name, run) => node.addEventListener(name, run, {signal: lifetime.signal});
    const installedScores = doc.getElementById("installed-scores");
    if (installedScores) by("song").querySelector('[value="custom"]').before(installedScores.content.cloneNode(true));
    let active, panelAbort, stage, device, cursor, pollTimer, pollAbort;
    let consoleState, keyLayout, pending = Promise.resolve(), pendingKeys = 0, playbackId, stoppingPlaybackId, later;
    let audio, preview = new Set(), musicEnds = 0;
    let musicVisual, musicRender, musicStage, asciiDraw, previewTimer, musicBusy = false, musicRequest = 0;
    let deadline = 0, remaining = null, timerHandle;
    let renderedCountdownPhase = "setup";
    let focusStart = null, focusElapsed = 0, focusHandle;
    let calibration, lightAppearance = null, calibrationFields;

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
        host.clearInterval(previewTimer);
        previewTimer = undefined;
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

    function tone(midi, start, duration, gentle = false) {
        if (!audio || audio.state !== "running" || !midi) return;
        const oscillator = audio.createOscillator();
        const gain = audio.createGain();
        oscillator.frequency.value = 440 * 2 ** ((midi - 69) / 12);
        if (gentle) shapePreviewGain(gain.gain, start, duration);
        else {
            gain.gain.setValueAtTime(.035, start);
            gain.gain.exponentialRampToValueAtTime(.0001, start + duration);
        }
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

    function clearMusicStage(hide = false) {
        host.cancelAnimationFrame(musicRender);
        musicRender = undefined;
        musicVisual = undefined;
        const scene = by("music-scene");
        delete scene.dataset.pulse;
        scene.dataset.playing = "false";
        asciiDraw = undefined;
        by("music-stage").hidden = true;
        context.onMusicStage?.(false);
        if (hide) {
            musicStage?.destroy();
            musicStage = undefined;
        } else {
            musicStage?.pause(true);
        }
    }

    function startMusicStage(result, art) {
        const notes = result.notes;
        const starts = noteStarts(notes), total = starts.at(-1);
        const panel = by("music-stage"), scene = by("music-scene");
        const progress = by("music-progress"), counter = by("music-time");
        const virtual = !result.buzzer && audio?.state === "running";
        const source = result.buzzer ? "실제 부저" : virtual ? "브라우저 소리" : "화면만";
        const stageStart = virtual ? audio.currentTime * 1000 + 45 : host.performance.now();
        const elapsed = () => (virtual ? audio.currentTime * 1000 : host.performance.now()) - stageStart;
        const chime = [];
        let chimeAt = (result.starAt ?? 0) * 1000;
        for (const [hz, seconds] of result.chime ?? []) {
            const length = seconds * 1000;
            chime.push({start: chimeAt, length, pitch: 69 + 12 * Math.log2(hz / 440)});
            chimeAt += length;
        }
        const end = Math.max(total, chime.at(-1) ? chimeAt : 0);
        if (!(end > 0)) return source;
        panel.hidden = false;
        context.onMusicStage?.(true);
        scene.dataset.playing = "true";
        by("music-source").textContent = source;
        by("music-title").textContent = result.label;
        progress.max = end;
        progress.value = 0;
        counter.textContent = `0초 / ${Math.ceil(end / 1000)}초`;
        const state = context.getState();
        const canvas = by("music-ascii");
        canvas.hidden = !art;
        scene.dataset.ascii = String(Boolean(art));
        if (art) {
            musicStage?.pause(true);
            asciiDraw = mountAscii(canvas, art, host.matchMedia?.("(prefers-reduced-motion: reduce)")?.matches);
        }
        if (state && !art) {
            musicStage ??= context.mountStage?.(by("music-cast"), {interactive: false});
            const character = ["chiikawa", "hachiware", "usagi"].includes(state.stage_character)
                ? state.stage_character : state.character_id;
            musicStage?.pause(doc.hidden);
            musicStage?.update({...state, character_id: character, activity: "idle", emotion: "happy",
                action: null, actionId: null, composite: false, animation: false, theme: "classic"});
        }
        if (virtual) {
            const events = notes.map(([pitch, length], index) => ({start: starts[index], length: length * .91, pitch}))
                .concat(chime.map(event => ({...event, length: event.length * .84}))).sort((a, b) => a.start - b.start);
            let cursor = 0;
            const schedule = () => {
                if (audio.state !== "running") return;
                cursor = fillPreview(events, cursor, elapsed(), 140, (pitch, start, length) =>
                    tone(pitch, (stageStart + start) / 1000, length / 1000, true));
            };
            schedule();
            previewTimer = host.setInterval(schedule, 45);
            musicEnds = (stageStart + end) / 1000;
        }
        musicVisual = true;
        let last = -2, lastSecond = 0;
        function draw() {
            if (!musicVisual) return;
            const time = Math.max(0, elapsed());
            const index = noteIndex(starts, time);
            if (index !== last) {
                if (index < 0 || !notes[index][0]) delete scene.dataset.pulse;
                else {
                    scene.dataset.pulse = String(index % 2);
                    scene.style.setProperty("--music-pulse", `${Math.min(360, notes[index][1])}ms`);
                }
                last = index;
            }
            asciiDraw?.(time);
            progress.value = Math.min(end, time);
            const second = Math.min(Math.ceil(end / 1000), Math.floor(time / 1000));
            if (second !== lastSecond) {
                counter.textContent = `${second}초 / ${Math.ceil(end / 1000)}초`;
                lastSecond = second;
            }
            if (time >= end) {
                counter.textContent = `${Math.ceil(end / 1000)}초 / ${Math.ceil(end / 1000)}초`;
                clearMusicStage();
                stopPreview();
                by("music-info").textContent = `${result.label} · 재생 끝`;
                return;
            }
            musicRender = host.requestAnimationFrame(draw);
        }
        draw();
        return source;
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
            const matrix = by("matrix");
            const order = device?.keypad_face ?? face;
            const labels = isPiano ? [...pitches, "−", "+", "모드"] : items;
            matrix.replaceChildren(...order.map(key => {
                const button = doc.createElement("button");
                button.type = "button";
                button.className = "desk-button";
                button.dataset.press = key;
                button.disabled = next.mode === "quiz" && key >= 4 && key !== 15;
                button.textContent = `S${key + 1} · ${labels[key] ?? (key === 15 ? "모드" : "—")}`;
                return button;
            }));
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
        for (const key of by("matrix").children) {
            key.toggleAttribute("data-target", Number(key.dataset.press) === next.target);
        }
        by("matrix-layout").hidden = device?.hardware.keypad.state !== "ready" && !device?.readings.keypad;
        if (novel && isPiano) {
            const notes = next.pianoEvents.filter(event => event.sequence > before.sequence);
            if (notes.length) stage?.play?.("hop");
            if (play && device?.hardware.buzzer.state !== "ready") {
                for (const note of notes) piano(note.key, next);
            }
        }
    }

    function readingValue(record, adjustedLight) {
        const data = record.data;
        if (!data) return "";
        const format = new Intl.NumberFormat("ko-KR", {maximumFractionDigits: 1});
        const value = (number, unit) => typeof number === "number" ? format.format(number) + unit : "—";
        switch (record.type) {
        case "light_relative": {
            const percent = adjustedLight ?? data.percent;
            return [value(percent, "%"), Number.isInteger(data.raw) ? `ADC ${data.raw}` : ""].filter(Boolean).join(" · ");
        }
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
        by("sensor-demo").hidden = !["none", "fake"].includes(result.mode);
        const items = {...result.hardware, ...result.readings};
        const entries = Object.entries(items).filter(([, record]) => record.state !== "disabled");
        const light = entries.find(([, record]) => record.type === "light_relative" &&
            Number.isInteger(record.data?.raw) && record.data.raw >= 0 && record.data.raw <= 1023)?.[1];
        const serviceCalibration = result.light_calibration;
        const endpoints = serviceCalibration ? [serviceCalibration.dark, serviceCalibration.bright] : calibration;
        const fields = (endpoints ?? [0, 1023]).join(":");
        if (calibrationFields !== fields) {
            [by("light-dark").value, by("light-bright").value] = fields.split(":");
            calibrationFields = fields;
        }
        by("light-scope").textContent = serviceCalibration
            ? "LDR 상대 밝기 표시, 조명 안내, 캐릭터의 밝기 반응에 적용됩니다."
            : "이 화면의 LDR 상대 밝기에 적용됩니다.";
        by("light-apply").disabled = !light && !serviceCalibration;
        const live = result.mode === "live";
        const adjusted = live ? light?.calibrated_percent : light && endpoints ? lightPercent(light.data.raw, ...endpoints) : null;
        lightAppearance = !live && light?.state === "ready" ? lightMode(adjusted ?? light.data.percent, lightAppearance) : null;
        const band = live ? lightBandLabel(doc.documentElement.dataset.ambient) : {evening: "저녁", morning: "아침"}[lightAppearance];
        by("readings").replaceChildren(...entries.flatMap(([name, record]) => {
            const title = doc.createElement("dt");
            const definition = doc.createElement("dd");
            const sample = readingValue(record, record === light ? adjusted : null);
            title.textContent = labels[name] ?? name;
            const details = [statuses[record.state], sample];
            if (record === light && band) details.push(band);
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

    let savingOled = false;
    function renderOled(result) {
        if (savingOled) return;
        const ready = result.hardware.oled.state === "ready";
        by("oled-choice").disabled = !ready;
        by("oled-choice").value = result.oled_idle || "follow";
        by("oled-status").textContent = ready ? "도구 사용을 마치면 선택한 화면으로 돌아와요." : "OLED 연결을 확인해 주세요.";
    }
    on(by("oled-choice"), "change", async () => {
        savingOled = true;
        const choice = by("oled-choice");
        choice.disabled = true;
        try {
            await send("oled-idle", {mode: choice.value}, result => {
                if (device) device.oled_idle = result.oled_idle;
            });
        } finally {
            savingOled = false;
            if (device) renderOled(device);
        }
    });

    function renderDrawingControls(result) {
        const ready = result.hardware.oled.state === "ready";
        const display = by("drawing-display");
        display.options[1].disabled = !ready;
        if (!ready) display.value = "web";
        by("clear-draw").disabled = !ready;
    }

    async function poll() {
        if (lifetime.signal.aborted) return;
        const state = context.getState();
        if (!doc.hidden && state) {
            const controller = new AbortController();
            pollAbort = controller;
            try {
                const {foreground, contextEpoch} = context.deviceInputContext();
                const params = new URLSearchParams({context_epoch: contextEpoch});
                if (foreground) {
                    params.set("foreground", "1");
                    params.set("client", client);
                    params.set("oled_view", active === "drawing" ? "drawing" : kinds[active] === "keypad" ? "keypad" : "idle");
                }
                if (cursor !== undefined) params.set("since", cursor);
                const requestedAt = host.performance.now();
                const result = await endpoint(`status?${params}`, {
                    signal: AbortSignal.any([controller.signal, AbortSignal.timeout(2500)]),
                });
                const latest = context.getState();
                if (controller.signal.aborted) return;
                context.onDeviceStatus(result, host.performance.now() - requestedAt);
                for (const event of result.events) {
                    if (event.type === "light-advice" && typeof event.value === "string") {
                        host.dispatchEvent(new host.CustomEvent("pocket-pi:light-advice", {detail: {message: event.value}}));
                    }
                }
                if (latest?.session_id !== state.session_id || latest?.generation !== state.generation) return;
                device = result;
                cursor = result.cursor;
                const ownsInput = result.owns_input && foreground && context.deviceInputContext().foreground;
                if (!pendingKeys) renderKeypad(result.keypad, {play: Boolean(ownsInput)});
                if (kinds[active] === "sensors") renderSensors(result);
                if (active === "oled") renderOled(result);
                if (active === "drawing") renderDrawingControls(result);
                if (active === "music" && result.output_feedback) by("music-info").textContent = result.output_feedback;
                if (active && result.error) error(result.error);
                if (!ownsInput) return;
                for (const event of result.events) {
                    if (event.type === "open-study") host.dispatchEvent(new host.CustomEvent("pocket-pi:open-study"));
                    if (event.type === "joystick" && event.context_epoch === contextEpoch) context.onJoystick(event, client);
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

    function countdownPhase() {
        return deadline ? "running" : remaining > 0 ? "paused" : "setup";
    }

    function showCountdown() {
        by("countdown").open = true;
        const control = by("timer-start");
        control.scrollIntoView({block: "nearest", inline: "nearest"});
        return control;
    }

    function joystickCountdown(action) {
        if (kinds[active] !== "timer") return null;
        renderTimer();
        if (action === "activate") {
            by("timer-start").click();
            return showCountdown();
        }
        if (countdownPhase() !== "setup") return null;
        const seconds = (timerSetting() ?? 0) / 1000;
        const adjust = action === "previous" ? 60 : -60;
        const next = Math.max(0, Math.min(999 * 60 + 59, seconds + adjust));
        by("minutes").value = Math.floor(next / 60);
        by("seconds").value = next % 60;
        remaining = null;
        by("timer-info").textContent = "";
        renderTimer();
        return showCountdown();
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
        const phase = countdownPhase();
        if (phase !== renderedCountdownPhase) {
            renderedCountdownPhase = phase;
            if (kinds[active] === "timer") context.onCountdownPhase();
        }
    }

    function renderFocus() {
        const elapsed = focusElapsed + (focusStart === null ? 0 : performance.now() - focusStart);
        const time = clockText(elapsed);
        if (by("focus-time").textContent !== time) by("focus-time").textContent = time;
        by("focus-start").textContent = focusStart !== null ? "일시정지" : focusElapsed ? "계속 공부" : "공부 시작";
    }

    on(by("focus-start"), "click", () => {
        const now = performance.now();
        if (focusStart === null) {
            focusStart = now;
            focusHandle = setInterval(renderFocus, 150);
        } else {
            focusElapsed += now - focusStart;
            focusStart = null;
            clearInterval(focusHandle);
        }
        renderFocus();
    });
    on(by("focus-reset"), "click", () => {
        focusStart = null;
        focusElapsed = 0;
        clearInterval(focusHandle);
        renderFocus();
    });
    on(by("light-form"), "submit", event => {
        event.preventDefault();
        const dark = by("light-dark").valueAsNumber;
        const bright = by("light-bright").valueAsNumber;
        if (lightPercent(0, dark, bright) === null) {
            by("light-status").textContent = "서로 다른 0–1023 정수를 입력해 주세요.";
            return;
        }
        const applied = "상대 밝기 표시를 보정했어요.";
        if (device?.light_calibration) {
            void send("light-calibration", {dark, bright}, result => {
                device.light_calibration = result.light_calibration;
                lightAppearance = null;
                by("light-status").textContent = applied;
                renderSensors(device);
            });
        } else {
            calibration = [dark, bright];
            by("light-status").textContent = applied;
            if (device) renderSensors(device);
        }
    });
    on(by("light-reset"), "click", () => {
        lightAppearance = null;
        calibrationFields = null;
        if (device?.light_calibration) {
            void send("light-calibration", {reset: true}, result => {
                device.light_calibration = result.light_calibration;
                by("light-status").textContent = "";
                renderSensors(device);
            });
        } else {
            calibration = undefined;
            by("light-status").textContent = "";
            if (device) renderSensors(device);
        }
    });
    for (const [name, unit] of [["light", "%"], ["temp", " °C"], ["humidity", "%"]]) {
        on(by(`demo-${name}`), "input", event => {
            by(`demo-${name}-value`).value = event.target.value + unit;
        });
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
        void send("drawing", {preset, display: by("drawing-display").value}, result => {
            paintDrawing(find("canvas"), result.geometry, preset);
            by("drawing-info").textContent = result.oled ? "OLED 표시 요청 · 화면 미리보기" : "화면 미리보기";
        });
    });
    on(by("clear-draw"), "click", () => void send("drawing", {clear: true}, () => {
        by("drawing-info").textContent = "OLED에 저장된 그림 지우기를 요청했어요.";
    }));
    on(by("song"), "change", () => {
        by("custom-notes").hidden = by("song").value !== "custom";
        by("score-file-panel").hidden = by("song").value !== "score";
    });
    on(by("music"), "click", async () => {
        if (musicBusy || !context.getState() || !panelAbort) return;
        unlockAudio();
        const preset = by("song").value;
        const input = by("melody").value.trim();
        if (preset === "custom" && !/^\d+:\d+(?:\s+\d+:\d+){3,23}$/.test(input)) {
            error("음표를 MIDI:길이(ms) 형식으로 4–24개 입력해 주세요.");
            return;
        }
        const panel = panelAbort;
        const version = ++musicRequest;
        musicBusy = true;
        by("music").disabled = true;
        try {
            let song = {preset}, art;
            if (preset === "custom") song = {notes: input.split(/\s+/).map(pair => pair.split(":").map(Number))};
            const scoreUrl = by("song").selectedOptions[0]?.dataset.scoreUrl;
            if (preset === "score" || scoreUrl) {
                let file = by("music-score").files?.[0];
                if (scoreUrl) {
                    const response = await fetch(scoreUrl, {signal: panel.signal});
                    if (!response.ok) throw new Error("설치된 곡 파일을 열 수 없어요.");
                    file = await response.blob();
                }
                if (!file || file.size > maxScoreBytes) throw new Error("4 MiB 이하의 곡 JSON 파일을 선택해 주세요.");
                try {
                    const scoreText = await file.text();
                    song = {score: parseScore(scoreText)};
                    const local = JSON.parse(scoreText);
                    if (local.ascii != null) art = parseAsciiStage(local.ascii);
                }
                catch (cause) {
                    if (cause instanceof SyntaxError) throw new Error("곡 파일이 올바른 JSON 형식이 아니에요.");
                    throw cause;
                }
            }
            if (panel.signal.aborted || version !== musicRequest) return;
            const previous = playbackId;
            if (previous) await send("stop", {playback_id: previous});
            if (panel.signal.aborted || version !== musicRequest) return;
            stopPreview();
            clearMusicStage();
            const id = host.crypto?.randomUUID?.() ?? Math.random().toString(36).slice(2);
            playbackId = id;
            await send("music", {...song, playback_id: id}, result => {
                if (id !== playbackId) return;
                const source = startMusicStage(result, art);
                by("music-info").textContent = `${result.label} · ${source}`;
            });
        } catch (cause) {
            if (!panel.signal.aborted) error(cause.message);
        } finally {
            if (panel === panelAbort) {
                musicBusy = false;
                by("music").disabled = false;
            }
        }
    });
    on(by("stop"), "click", () => {
        musicRequest++;
        if (!playbackId) return;
        const id = playbackId;
        playbackId = null;
        stoppingPlaybackId = id;
        stopPreview();
        clearMusicStage();
        void send("stop", {playback_id: id}, () => {
            if (stoppingPlaybackId === id) stoppingPlaybackId = null;
            if (!playbackId) by("music-info").textContent = "재생을 멈췄어요.";
        });
    });
    on(by("led"), "click", () => void send("led", {}, result => {
        by("sensor-info").textContent = `${result.seconds}초 동안 LED를 켭니다.`;
    }));
    on(doc, "visibilitychange", () => {
        stage?.pause(doc.hidden || consoleState?.mode !== "piano");
        musicStage?.pause(doc.hidden || !musicVisual);
        if (doc.hidden) pollAbort?.abort();
    });
    on(host, "pocket-pi:ambient", () => {
        if (kinds[active] === "sensors" && device?.mode === "live") renderSensors(device);
    });

    function close() {
        if (active === "music") {
            const state = context.getState();
            for (const id of new Set([playbackId, stoppingPlaybackId].filter(Boolean))) {
                if (state) void endpoint("stop", {data: {generation: state.generation, playback_id: id},
                    keepalive: true, signal: AbortSignal.timeout(1500)}).catch(() => {});
            }
        }
        playbackId = stoppingPlaybackId = null;
        clearMusicStage(true);
        musicBusy = false;
        by("music").disabled = false;
        by("music-info").textContent = "";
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
        if (kinds[tool] === "timer") {
            renderTimer();
            renderFocus();
        }
        if (kinds[tool] === "sensors") {
            if (tool === "lighting") by("calibration").open = true;
            if (device) renderSensors(device);
        }
        if (tool === "oled" && device) renderOled(device);
        if (tool === "drawing" && device) renderDrawingControls(device);
        if (kinds[tool] === "keypad") {
            if (consoleState) renderKeypad(consoleState);
            if (tool === "games" && consoleState?.mode !== "mole") await keyAction({mode: "mole"});
            if (tool === "piano" && consoleState?.mode !== "piano") await keyAction({mode: "piano"});
        }
    }

    function destroy() {
        close();
        lifetime.abort();
        pollAbort?.abort();
        clearTimeout(pollTimer);
        clearInterval(timerHandle);
        clearInterval(focusHandle);
        stopPreview();
        if (audio) void audio.close().catch(() => {});
        view.remove();
        stylesheet.remove();
    }
    void poll();
    return {open, close, destroy, countdownPhase, showCountdown, joystickCountdown};
}
