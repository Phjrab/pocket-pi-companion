import {mountChat} from "./chat.mjs";

const element = (id) => document.getElementById(id);
const desk = element("desk");
const stageSlot = element("character-stage");
const stageNotice = element("stage-notice");
const stageReaction = element("character-reaction");
const toolsList = element("tools-list");
const toolNotice = element("tool-notice");
const slots = {study: element("study-slot"), tools: element("tools-slot"), exhibit: element("exhibit-slot")};
const chatPanel = element("chat-panel"), toolsPanel = element("tools-panel");
const chatButton = element("open-chat"), toolsButton = element("open-tools");
const toolsTitle = element("tools-title"), backButton = element("back-tools");
const characterChoice = element("character-choice"), themeChoice = element("theme-choice");
const animationChoice = element("animation-choice"), deskError = element("desk-error");
const settings = [characterChoice, themeChoice, animationChoice];
const characterNames = Object.fromEntries(Array.from(characterChoice.options, ({value, textContent}) => [value, textContent]));
const toolNames = new Map(Array.from(toolsList.querySelectorAll("[data-tool]"),
    (button) => [button.dataset.tool, button.textContent]));
const activityLabels = {
    idle: "대기 중", listening: "듣는 중", transcribing: "음성을 글로 옮기는 중", thinking: "생각 중",
    speaking: "말하는 중", sleep: "쉬는 중", sleeping: "쉬는 중", touch: "반응 중", error: "연결 확인",
};

let state = null;
let stateRead = null;
let stateWrite = null;
let stateVersion = 0;
let online = false;
let stage = null;
let mountStage = null;
let panel = "none";
let activeTool = null;
let toolVersion = 0;
let suspended = false;
let ended = false;
const modules = {};

async function request(path, data, options = {}) {
    const response = await fetch(path, data === undefined ? {signal: AbortSignal.timeout(5000), ...options} : {
        ...options, method: "POST", redirect: "error", headers: {"Content-Type": "application/json"}, body: JSON.stringify(data),
    });
    if (!response.ok) {
        const body = path.startsWith("/api/companion/") && response.headers.get("Content-Type")?.startsWith("application/json")
            ? await response.json().catch(() => null) : null;
        throw Object.assign(new Error("Request failed"), {status: response.status, publicMessage: body?.error});
    }
    return response.json();
}

const context = {
    getState: () => state,
    mountStage: (slot, options) => mountStage?.(slot, options),
    refresh,
};
const chat = mountChat(chatPanel, {
    ...context, getState: () => (online && !stateWrite ? state : null), request, characterNames,
});

function showError(message) {
    deskError.textContent = message;
    deskError.hidden = !message;
}

function syncSettings() {
    for (const control of settings) control.disabled = !online || Boolean(stateWrite);
    if (!state) return;
    characterChoice.value = state.character_id;
    themeChoice.value = state.theme;
    animationChoice.setAttribute("aria-pressed", String(state.animation));
}

function applyState(next) {
    const previous = state;
    state = next;
    online = true;
    syncSettings();
    const name = element("character-name"), activity = element("character-activity");
    if (previous?.character_id !== next.character_id) name.textContent = characterNames[next.character_id] || "캐릭터";
    if (previous?.activity !== next.activity) activity.textContent = activityLabels[next.activity] || "대기 중";
    const reaction = next.activity === "idle" && typeof next.reaction === "string" ? next.reaction.trim() : "";
    if (stageReaction.textContent !== reaction) stageReaction.textContent = reaction;
    stageReaction.hidden = !reaction;
    if (!previous || Object.keys(next).some((key) => previous[key] !== next[key])) stage?.update(next);
    chat.update(next);
}

function refresh() {
    if (stateWrite) return stateWrite;
    if (stateRead) return stateRead;
    const version = stateVersion;
    const read = request("/api/state").then((next) => {
        if (version === stateVersion && !ended) {
            if (!online) showError("");
            applyState(next);
        }
        return state;
    }).catch(() => {
        if (version === stateVersion && !ended) {
            online = false;
            showError("화면 연결을 확인해 주세요.");
            syncSettings();
            chat.update(state);
        }
        return state;
    }).finally(() => {
        if (stateRead === read) stateRead = null;
    });
    stateRead = read;
    return read;
}

function changeSettings(changes) {
    if (!online || !state || stateWrite) return;
    if (Object.entries(changes).every(([name, value]) => state[name] === value)) return;
    stateVersion++;
    stateRead = null;
    stateWrite = request("/api/state", changes, {signal: AbortSignal.timeout(5000)}).then((next) => {
        if (!ended) { showError(""); applyState(next); }
    }).catch(() => {
        if (!ended) showError("화면 설정을 변경하지 못했습니다.");
    }).finally(() => {
        stateWrite = null;
        syncSettings();
        chat.update(state);
    }).then(() => state);
    for (const control of settings) control.disabled = true;
    chat.update(state);
}

function toolType(name) {
    return name === "study" || name === "exhibit" ? name : "tools";
}

function closeTool() {
    toolVersion++;
    if (activeTool) modules[toolType(activeTool)]?.instance?.close();
    for (const slot of Object.values(slots)) slot.hidden = true;
    activeTool = null;
    toolNotice.hidden = true;
    toolsList.hidden = false;
    toolsTitle.textContent = "도구";
    backButton.hidden = true;
}

function showPanel(next, moveFocus = true) {
    if (next === panel) return;
    const previous = panel;
    if (previous === "tools") closeTool();
    panel = next;
    desk.dataset.panel = next;
    chatPanel.hidden = next !== "chat";
    toolsPanel.hidden = next !== "tools";
    chatButton.setAttribute("aria-expanded", String(next === "chat"));
    toolsButton.setAttribute("aria-expanded", String(next === "tools"));
    chat.show(next === "chat");
    if (!moveFocus) return;
    const focus = next === "chat" ? element("chat-title") : next === "tools" ? toolsTitle :
        previous === "chat" ? chatButton : toolsButton;
    if (focus.getClientRects().length) focus.focus({preventScroll: true});
}

function loadTool(type) {
    if (modules[type]) return modules[type].ready;
    const entry = {};
    modules[type] = entry;
    const source = {
        study: () => import("../study/study.mjs"),
        tools: () => import("../tools/tools.mjs"),
        exhibit: () => import("../characters/exhibit.mjs"),
    }[type]();
    entry.ready = source.then((module) => {
        if (ended) return null;
        if (type === "exhibit") {
            let exhibit;
            const close = () => { exhibit?.destroy(); exhibit = null; };
            entry.instance = {open() { exhibit = module.mountDeskExhibit(slots.exhibit); }, close, destroy: close};
        } else {
            const mount = type === "study" ? module.mountStudy : module.mountTools;
            entry.instance = mount(slots[type], context);
        }
        return entry.instance;
    }).catch(() => {
        delete modules[type];
        return null;
    });
    return entry.ready;
}

function reportTool(message) {
    toolNotice.textContent = message;
    toolNotice.hidden = !message;
}

async function openTool(name) {
    if (!toolNames.has(name)) return;
    showPanel("tools", false);
    closeTool();
    const version = toolVersion;
    const type = toolType(name);
    activeTool = name;
    toolsList.hidden = true;
    backButton.hidden = false;
    toolsTitle.textContent = toolNames.get(name);
    toolsTitle.focus({preventScroll: true});
    reportTool("도구를 여는 중…");
    const tool = await loadTool(type);
    if (version !== toolVersion || ended) return;
    if (!tool) { reportTool("도구를 열지 못했습니다."); return; }
    slots[type].hidden = false;
    try {
        await tool.open(name);
        if (version === toolVersion) reportTool("");
    } catch {
        if (version === toolVersion) reportTool("도구를 열지 못했습니다.");
    }
}

function resize() {
    const viewport = window.visualViewport;
    const height = viewport && Math.abs(viewport.scale - 1) < 0.01 ? viewport.height : window.innerHeight;
    desk.style.setProperty("--visible-height", `${Math.floor(height)}px`);
    desk.toggleAttribute("data-short", height < 480);
    desk.toggleAttribute("data-tiny", height < 300);
    chat.resize();
}

function pauseStage() {
    stage?.pause(suspended || document.hidden);
}

function startStage() {
    if (!mountStage || stage || ended || suspended) return;
    stage = mountStage(stageSlot);
    if (state) stage.update(state);
    pauseStage();
}

characterChoice.addEventListener("change", () => changeSettings({character_id: characterChoice.value}));
themeChoice.addEventListener("change", () => changeSettings({theme: themeChoice.value}));
animationChoice.addEventListener("click", () => changeSettings({animation: !state.animation}));
chatButton.addEventListener("click", () => showPanel(panel === "chat" ? "none" : "chat"));
toolsButton.addEventListener("click", () => showPanel(panel === "tools" ? "none" : "tools"));
element("collapse-chat").addEventListener("click", () => showPanel("none"));
element("collapse-tools").addEventListener("click", () => showPanel("none"));
backButton.addEventListener("click", () => { closeTool(); toolsTitle.focus({preventScroll: true}); });
toolsList.addEventListener("click", (event) => {
    const button = event.target.closest("[data-tool]");
    if (button) void openTool(button.dataset.tool);
});
window.addEventListener("pocket-pi:open-study", () => { if (!suspended) void openTool("study"); });
window.addEventListener("resize", resize);
window.visualViewport?.addEventListener("resize", resize);
document.addEventListener("visibilitychange", () => {
    pauseStage();
    if (!document.hidden && !suspended) void refresh();
});

const polling = window.setInterval(() => { if (!document.hidden && !suspended) void refresh(); }, 750);
window.addEventListener("pagehide", (event) => {
    suspended = true;
    stage?.destroy();
    stage = null;
    chat.leave();
    if (panel === "tools") showPanel("none", false);
    if (event.persisted) return;
    ended = true;
    window.clearInterval(polling);
    for (const {instance} of Object.values(modules)) instance?.destroy();
});
window.addEventListener("pageshow", (event) => {
    if (!event.persisted) return;
    suspended = false;
    resize();
    startStage();
    void refresh();
});

resize();
void refresh();
void import("../characters/stage.mjs").then((module) => {
    if (ended) return;
    mountStage = module.mountStage;
    startStage();
}).catch(() => {
    stageNotice.textContent = "캐릭터 화면을 불러오지 못했습니다.";
    stageNotice.hidden = false;
});
// Physical keypad events remain available while the tool menu is closed.
void loadTool("tools");
