import {STEPS, availability, evaluate, progress} from "./steps.mjs";

const list = document.getElementById("selftest-steps");
const mode = document.getElementById("selftest-mode");
const saved = document.getElementById("selftest-saved");
const results = {};
const running = new Set();
let status = null;

async function post(path, body) {
    const response = await fetch(path, {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(body)});
    const data = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(data.error || "요청에 실패했어요.");
    return data;
}

function button(label, onClick, primary = false) {
    const element = document.createElement("button");
    element.type = "button";
    element.textContent = label;
    if (primary) element.className = "primary";
    element.addEventListener("click", onClick);
    return element;
}

function setResult(step, result) {
    results[step.id] = result;
    render();
}

function card(step) {
    const item = document.createElement("li");
    item.className = "step";
    item.dataset.step = step.id;
    const result = results[step.id];
    const unavailable = status && availability(step, status);
    const title = document.createElement("h2");
    const badge = document.createElement("span");
    badge.className = "badge";
    badge.dataset.status = result?.status ?? unavailable?.status ?? "WAIT";
    badge.textContent = result?.status ?? unavailable?.status ?? (running.has(step.id) ? "진행 중" : "대기");
    title.append(step.title, badge);
    const prompt = document.createElement("p");
    prompt.textContent = unavailable ? `${unavailable.detail} (실패 아님)` : step.prompt;
    item.append(title, prompt);
    if (unavailable) return item;
    const hardware = status?.hardware?.[step.device];
    if (hardware && hardware.state !== "ready") {
        const note = document.createElement("p");
        note.className = "live";
        note.textContent = `장치 상태: ${hardware.state} ${hardware.reason || ""}`;
        item.append(note);
    }
    if (result?.detail) {
        const detail = document.createElement("p");
        detail.className = "live";
        detail.textContent = result.detail;
        item.append(detail);
    }
    const actions = document.createElement("div");
    actions.className = "actions";
    if (step.kind === "auto") {
        if (running.has(step.id) && !result) {
            const live = document.createElement("p");
            live.className = "live";
            live.dataset.live = step.id;
            live.textContent = progress(step, status);
            item.append(live);
            if (step.id === "keypad") item.append(keypad());
            actions.append(button("실패로 기록", () => {
                running.delete(step.id);
                setResult(step, {status: "FAIL", detail: `시간 내 미감지 (${progress(step, status)})`});
            }));
        } else {
            actions.append(button(result ? "다시" : "시작", async () => {
                delete results[step.id];
                await post("/api/selftest/reset", {});
                running.add(step.id);
                render();
            }, !result));
        }
    } else {
        actions.append(button(step.id === "buzzer" ? "소리 내기" : step.id === "led" ? "켜기" : "표시", async () => {
            try {
                await post("/api/selftest/output", {device: step.output});
                running.add(step.id);
            } catch (error) {
                setResult(step, {status: "FAIL", detail: error.message});
            }
            render();
        }, true));
        if (running.has(step.id)) {
            actions.append(button("예", () => { running.delete(step.id); setResult(step, {status: "PASS", detail: "사람 확인: 예"}); }));
            actions.append(button("아니오", () => { running.delete(step.id); setResult(step, {status: "FAIL", detail: "사람 확인: 아니오"}); }));
        }
    }
    if (!result) actions.append(button("건너뛰기", () => { running.delete(step.id); setResult(step, {status: "SKIP", detail: ""}); }));
    item.append(actions);
    return item;
}

function keypad() {
    const grid = document.createElement("div");
    grid.className = "keys";
    const seen = new Set(status?.seen?.keys ?? []);
    const face = status?.keypad_face ?? [...Array(16).keys()];
    face.forEach((key, position) => {
        const cell = document.createElement("span");
        cell.textContent = String(position + 1);
        if (seen.has(key)) cell.dataset.seen = "";
        grid.append(cell);
    });
    return grid;
}

let shape = "";

// Rebuild cards only when their structure changes, so buttons are not
// replaced under the pointer; live values are updated in place.
function render() {
    const next = JSON.stringify([results, [...running], STEPS.map(step => status && availability(step, status)),
        Object.entries(status?.hardware ?? {}).map(([name, value]) => [name, value.state])]);
    if (next !== shape) {
        shape = next;
        list.replaceChildren(...STEPS.map(card));
        return;
    }
    for (const live of list.querySelectorAll("[data-live]")) {
        const step = STEPS.find(item => item.id === live.dataset.live);
        live.textContent = progress(step, status);
    }
    const seen = new Set(status?.seen?.keys ?? []);
    const face = status?.keypad_face ?? [...Array(16).keys()];
    list.querySelectorAll(".keys span").forEach((cell, position) => cell.toggleAttribute("data-seen", seen.has(face[position])));
}

async function poll() {
    try {
        const response = await fetch("/api/selftest/status", {cache: "no-store"});
        status = await response.json();
        mode.textContent = `장치 모드: ${status.mode}${status.error ? ` · 오류: ${status.error}` : ""}`;
        for (const step of STEPS) {
            if (step.kind !== "auto" || results[step.id]) continue;
            const result = evaluate(step, status);
            // Profile availability is shown live, never stored as a result.
            if (result && running.has(step.id) && result.status !== "DISABLED") {
                running.delete(step.id);
                results[step.id] = result;
            }
        }
        render();
    } catch {
        mode.textContent = "장치 상태를 읽지 못했어요.";
    }
}

document.getElementById("selftest-save").addEventListener("click", async () => {
    const payload = {};
    for (const step of STEPS) {
        const unavailable = status && availability(step, status);
        payload[step.id] = results[step.id] ?? unavailable ?? {status: "SKIP", detail: "진행하지 않음"};
    }
    try {
        const data = await post("/api/selftest/result", {results: payload});
        saved.textContent = `저장됨: ${data.saved}`;
    } catch (error) {
        saved.textContent = error.message;
    }
});

render();
void poll();
setInterval(poll, 250);
