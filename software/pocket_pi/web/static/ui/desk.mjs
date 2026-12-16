import {mountChat} from "./chat.mjs";
import {mountAmbient} from "./ambient.mjs";
import {actionControls, isEditable, isInView, joystickAction, scrollByStep, sideAction, stepChoice, stepPanel} from "./joystick.mjs";

const element = (id) => document.getElementById(id);
const desk = element("desk");
const stageSlot = element("character-stage");
const stageNotice = element("stage-notice");
const stageReaction = element("character-reaction");
const reactionText = element("reaction-text"), reactionReason = element("reaction-reason");
const toolsList = element("tools-list");
const toolsScroll = element("tools-scroll"), chatHistory = element("chat-history");
const shortcuts = element("dock-shortcuts");
const studyShortcut = shortcuts.querySelector('[data-dock-tool="study"]');
studyShortcut.setAttribute("aria-pressed", "false");
const toolNotice = element("tool-notice");
const slots = {study: element("study-slot"), tools: element("tools-slot")};
const chatPanel = element("chat-panel"), toolsPanel = element("tools-panel");
const chatButton = element("open-chat"), toolsButton = element("open-tools");
const chatTitle = element("chat-title");
const dockChatTarget = element("dock-chat-target");
const toolsTitle = element("tools-title"), backButton = element("back-tools");
const menuTitle = toolsTitle.textContent;
const characterChoice = element("character-choice"), themeChoice = element("theme-choice");
const animationChoice = element("animation-choice"), deskError = element("desk-error");
const lightAdvice = element("light-advice"), lightMessage = element("light-advice-message");
const ambient = mountAmbient(element("home-environment"));
const ambientMood = element("home-environment-mood");
const settings = [characterChoice, themeChoice, animationChoice];
const characterOrder = Array.from(characterChoice.options, ({value}) => value);
const characterNames = Object.fromEntries(Array.from(characterChoice.options, ({value, textContent}) => [value, textContent]));
const pocketCharacters = new Set(Array.from(element("pocket-characters").children, ({value}) => value));
const backdropImages = new Set(["attic", "christmas", "garden", "seaside"]);
const actionThemes = {"tree-mode": "evergreen", "snow-globe": "tree"};
const themeButtons = Array.from(desk.querySelectorAll("[aria-pressed][data-stage-action], [aria-pressed][data-dock-action]"));
const toolNames = new Map(Array.from(toolsList.querySelectorAll("[data-tool]"),
    (button) => [button.dataset.tool, button.textContent]));
const toolTargets = {timer: "focus", keypad: "piano"};
const activityLabels = {
    idle: "대기 중", listening: "듣는 중", transcribing: "음성을 글로 옮기는 중", thinking: "생각 중",
    speaking: "말하는 중", sleep: "쉬는 중", sleeping: "쉬는 중", touch: "반응 중", error: "연결 확인",
};
const ambientMoods = {dark: {emotion: "sleepy", label: "졸림"}, bright: {emotion: "happy", label: "활기참"}};

let sidewaysJoystick = false;
let state = null;
let stateRead = null;
let stateWrite = null;
let stateVersion = 0;
let online = false;
let stage = null;
let mountStage = null;
let hand = null;
let studyCameraActive = false;
let musicStageActive = false;
let panel = "none";
let activeTool = null;
let studyReturn = null;
let toolVersion = 0;
let suspended = false;
let ended = false;
let contextEpoch = 0;
let lastJoystickSeq = -1;
let joystickSelection = null;
let composing = null;
let editing = false;
let foreground = false;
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

const volumeSlider = element("music-volume");
const volumeValue = element("music-volume-value");
let volumeTimer, pendingVolume, writingVolume = false;

async function loadMusicVolume() {
    try {
        const {level} = await request("/api/devices/music-volume");
        if (!Number.isInteger(level) || pendingVolume || writingVolume) return;
        volumeSlider.value = String(level);
        volumeValue.textContent = level + "%";
        volumeSlider.disabled = false;
    } catch { /* Retry after returning to the window. */ }
}

async function sendMusicVolume() {
    clearTimeout(volumeTimer);
    volumeTimer = null;
    if (writingVolume || !pendingVolume) return;
    const update = pendingVolume;
    pendingVolume = null;
    writingVolume = true;
    try {
        await request("/api/devices/music-volume", update);
    } catch {
        showError("음악 부저 음량을 적용하지 못했어요.");
    } finally {
        writingVolume = false;
        if (pendingVolume) void sendMusicVolume();
        else if (update.save) void loadMusicVolume();
    }
}

function setMusicVolume(save) {
    const level = Number(volumeSlider.value);
    volumeValue.textContent = level + "%";
    pendingVolume = {level, save};
    if (save) void sendMusicVolume();
    else if (!volumeTimer) volumeTimer = setTimeout(sendMusicVolume, 55);
}
volumeSlider.addEventListener("input", () => setMusicVolume(false));
volumeSlider.addEventListener("change", () => setMusicVolume(true));
window.addEventListener("focus", loadMusicVolume);
void loadMusicVolume();

const context = {
    onMusicStage(active) {
        if (musicStageActive === active) return;
        musicStageActive = active;
        pauseStage();
    },
    getState: () => state,
    mountStage: (slot, options) => mountStage?.(slot, options),
    refresh,
    deviceInputContext() {
        syncJoystickEnvironment();
        return {foreground, contextEpoch};
    },
    onJoystick: handleJoystick,
    handStream: () => hand?.stream,
    onStudyCamera(running) {
        if (studyCameraActive === running) return;
        studyCameraActive = running;
        hand?.sync();
    },
    onDeviceStatus(status, requestTime) {
        if (!suspended && !document.hidden) ambient.update(status, requestTime);
        // Left/right hints only when the stick reports both axes.
        const axes = status?.readings?.joystick?.data;
        const wired = Number.isFinite(axes?.x) && Number.isFinite(axes?.y);
        if (wired !== sidewaysJoystick) {
            sidewaysJoystick = wired;
            syncJoystickHints();
        }
    },
    onCountdownPhase() {
        if (panel === "tools" && activeTool === "timer") {
            rearmJoystick();
            syncJoystickHints();
        }
    },
};
const chat = mountChat(chatPanel, {
    ...context, getState: () => (online && !stateWrite ? state : null), request, characterNames,
});

function showError(message) {
    deskError.textContent = message;
    deskError.hidden = !message;
}

function syncLightAdvice() {
    lightAdvice.hidden = panel !== "none" || !lightMessage.textContent;
}

function syncAmbientMood() {
    const mood = ambientMoods[document.documentElement.dataset.ambient];
    const original = pocketCharacters.has(state?.stage_character || state?.character_id);
    const resting = state?.activity === "idle" && !state.action && (!state.emotion || state.emotion === mood?.emotion);
    const label = original && resting && mood ? mood.label : "";
    if (ambientMood.lastElementChild.textContent !== label) ambientMood.lastElementChild.textContent = label;
    ambientMood.hidden = !label;
}

function syncSettings() {
    for (const control of settings) control.disabled = !online || Boolean(stateWrite);
    hand?.sync();
    if (!state) return;
    characterChoice.value = state.stage_character || state.character_id;
    themeChoice.value = state.theme;
    animationChoice.setAttribute("aria-pressed", String(state.animation));
    for (const button of themeButtons) {
        const action = button.dataset.stageAction || button.dataset.dockAction;
        button.setAttribute("aria-pressed", String(state.theme === actionThemes[action]));
    }
}

function applyState(next) {
    const previous = state;
    if (previous && previous.session_id !== next.session_id) hand?.stop();
    else if (previous && (previous.generation !== next.generation ||
        previous.stage_character !== next.stage_character || previous.character_id !== next.character_id ||
        previous.theme !== next.theme)) hand?.resetPointer();
    state = next;
    syncAmbientMood();
    if (previous?.session_id !== next.session_id || previous?.generation !== next.generation) resetJoystickContext();
    online = true;
    syncSettings();
    const name = element("character-name"), activity = element("character-activity");
    const stageCharacter = next.stage_character || next.character_id;
    if ((previous?.stage_character || previous?.character_id) !== stageCharacter) {
        name.textContent = characterNames[stageCharacter] || "캐릭터";
    }
    const chatTarget = stageCharacter === next.character_id ? "" : ` · ${characterNames[next.character_id] || "캐릭터"}`;
    const chatName = `대화${chatTarget}`;
    if (chatTitle.textContent !== chatName) chatTitle.textContent = chatName;
    if (dockChatTarget.textContent !== chatTarget) dockChatTarget.textContent = chatTarget;
    dockChatTarget.hidden = !chatTarget;
    if (previous?.theme !== next.theme || previous?.character_id !== next.character_id || previous?.local_period !== next.local_period) {
        const backdrop = backdropImages.has(next.theme) && pocketCharacters.has(next.character_id)
            ? `url('/characters/${next.character_id}/reference-stage/themes/${next.theme}.webp')` : "none";
        desk.dataset.theme = next.theme === "auto" ? (next.local_period || "day") : next.theme;
        desk.style.setProperty("--desk-scene-image", backdrop);
    }
    if (previous?.activity !== next.activity) activity.textContent = activityLabels[next.activity] || "대기 중";
    const reaction = next.activity === "idle" && typeof next.reaction === "string" ? next.reaction.trim() : "";
    const reason = reaction ? next.reaction_reason || "" : "";
    if (reactionText.textContent !== reaction) reactionText.textContent = reaction;
    if (reactionReason.textContent !== reason) reactionReason.textContent = reason;
    reactionReason.hidden = !reason;
    stageReaction.hidden = !reaction;
    if (!previous || Object.keys(next).some((key) => previous[key] !== next[key])) stage?.update(next);
    if (panel === "none" && !pocketCharacters.has(stageCharacter) && next.emotion === "hop" &&
        previous?.session_id === next.session_id && previous?.generation === next.generation && previous.actionId !== next.actionId) {
        stage?.deskAction?.("rebuild");
    }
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

function changeSettings(changes, expectedGeneration) {
    if (!online || !state || stateWrite) return;
    if (Object.entries(changes).every(([name, value]) => state[name] === value)) return;
    hand?.resetPointer();
    if ("stage_character" in changes || "character_id" in changes) rearmJoystick();
    const payload = expectedGeneration === undefined ? changes : {...changes, expected_generation: expectedGeneration};
    stateVersion++;
    stateRead = null;
    let conflict = false;
    stateWrite = request("/api/state", payload, {signal: AbortSignal.timeout(5000)}).then((next) => {
        if (!ended) { showError(""); applyState(next); }
    }).catch((cause) => {
        conflict = expectedGeneration !== undefined && cause.status === 409;
        if (!ended && !conflict) showError("화면 설정을 변경하지 못했습니다.");
    }).finally(() => {
        stateWrite = null;
        syncSettings();
        chat.update(state);
    }).then(() => conflict && !ended ? refresh() : state);
    for (const control of settings) control.disabled = true;
    hand?.sync();
    chat.update(state);
}

function toolType(name) {
    return name === "study" ? name : "tools";
}

function closeTool() {
    toolVersion++;
    if (activeTool) modules[toolType(activeTool)]?.instance?.close();
    for (const slot of Object.values(slots)) slot.hidden = true;
    activeTool = null;
    studyReturn = null;
    studyShortcut.setAttribute("aria-pressed", "false");
    toolNotice.hidden = true;
    toolsList.hidden = false;
    toolsTitle.textContent = menuTitle;
    backButton.hidden = true;
}

function showPanel(next, moveFocus = true) {
    if (next === panel) return;
    hand?.resetPointer();
    const previous = panel;
    if (previous === "tools") closeTool();
    panel = next;
    hand?.sync();
    desk.dataset.panel = next;
    chatPanel.hidden = next !== "chat";
    toolsPanel.hidden = next !== "tools";
    syncLightAdvice();
    chatButton.setAttribute("aria-expanded", String(next === "chat"));
    toolsButton.setAttribute("aria-expanded", String(next === "tools"));
    chat.show(next === "chat");
    resetJoystickContext();
    if (!moveFocus) return;
    const focus = next === "chat" ? chatTitle : next === "tools" ? toolsTitle :
        previous === "chat" ? chatButton : toolsButton;
    if (focus.getClientRects().length) focus.focus({preventScroll: true});
}

function loadTool(type) {
    if (modules[type]) return modules[type].ready;
    const entry = {};
    modules[type] = entry;
    const source = type === "study" ? import("../study/study.mjs") : import("../tools/tools.mjs");
    entry.ready = source.then((module) => {
        if (ended) return null;
        const mount = type === "study" ? module.mountStudy : module.mountTools;
        entry.instance = mount(slots[type], context);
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

async function openTool(name, fromJoystick = false) {
    if (!toolNames.has(name)) return;
    // The GPIO button and the dock share this path, including during lazy loading.
    if (name === "study" && activeTool === "study") {
        const previous = studyReturn;
        if (previous.panel !== "tools") showPanel(previous.panel);
        else if (previous.tool) return openTool(previous.tool);
        else {
            showToolMenu();
            toolsScroll.scrollTop = previous.scroll;
        }
        return;
    }
    const origin = name === "study" ? {panel, tool: activeTool, scroll: toolsScroll.scrollTop} : null;
    showPanel("tools", false);
    closeTool();
    studyReturn = origin;
    if (origin) studyShortcut.setAttribute("aria-pressed", "true");
    const version = toolVersion;
    const type = toolType(name);
    activeTool = name;
    toolsList.hidden = true;
    backButton.hidden = false;
    toolsTitle.textContent = toolNames.get(name);
    toolsTitle.focus({preventScroll: true});
    toolsScroll.scrollTop = 0;
    resetJoystickContext();
    reportTool("도구를 여는 중…");
    const tool = await loadTool(type);
    if (version !== toolVersion || ended) return;
    if (!tool) { reportTool("도구를 열지 못했습니다."); return; }
    slots[type].hidden = false;
    try {
        await tool.open(toolTargets[name] || name);
        if (version === toolVersion) {
            reportTool("");
            syncJoystickHints();
            if (fromJoystick && name === "timer") selectJoystick(tool.showCountdown?.() ?? null);
        }
    } catch {
        if (version === toolVersion) reportTool("도구를 열지 못했습니다.");
    }
}

function selectCharacter(id, expectedGeneration) {
    if (!id) return;
    const field = state?.stage_character === undefined && pocketCharacters.has(id) ? "character_id" : "stage_character";
    changeSettings({[field]: id}, expectedGeneration);
}

function showToolMenu() {
    closeTool();
    toolsScroll.scrollTop = 0;
    toolsTitle.focus({preventScroll: true});
    resetJoystickContext();
}

function useMenuButton(button, fromJoystick = false) {
    if (fromJoystick && button?.matches("a[href]")) button.click();
    if (button?.hasAttribute("data-quick-chat")) showPanel("chat");
    if (button?.hasAttribute("data-hand-game")) {
        showPanel("none");
        hand?.startGame();
    }
    if (button?.dataset.tool) void openTool(button.dataset.tool, fromJoystick);
    if (button?.dataset.stageAction) void runStageAction(button.dataset.stageAction);
}

function rearmJoystick() {
    contextEpoch++;
    lastJoystickSeq = -1;
}

function selectJoystick(control) {
    if (control === joystickSelection) return;
    joystickSelection?.removeAttribute("data-joystick-selected");
    joystickSelection = control;
    joystickSelection?.setAttribute("data-joystick-selected", "");
}

function joystickControls() {
    if (panel === "chat") return actionControls(chatPanel, "#chat-mic, #chat-cancel, #chat-send");
    if (panel === "tools") {
        if (!activeTool) return actionControls(toolsList, "button, a[href]");
        if (activeTool !== "timer") return actionControls(slots[toolType(activeTool)], "button, summary, select");
    }
    return [];
}

function syncJoystickHints() {
    const paused = "입력 중 · 조이스틱 대기";
    const side = text => sidewaysJoystick ? ` · ${text}` : "";
    const phase = modules.tools?.instance?.countdownPhase?.();
    const timerHint = phase === "running" ? "클릭 일시정지 · 길게 목록" : phase === "paused"
        ? "클릭 계속 · 길게 목록" : "↑ +1분 · ↓ −1분 · 클릭 시작 · 길게 목록";
    element("home-joystick-hint").textContent = editing ? paused
        : (sidewaysJoystick ? "↑↓ 캐릭터 · ←→ 배경" : "↑↓ 캐릭터") + " · 클릭 반응 · 길게 메뉴";
    element("chat-joystick-hint").textContent = editing ? paused : "↑↓ 기록/조작 · 클릭 선택 · 길게 접기" + side("←→ 도구");
    element("tools-joystick-hint").textContent = editing ? paused : activeTool === "timer" ? timerHint : activeTool
        ? "↑↓ 스크롤/조작 · 클릭 선택 · 길게 목록" : "↑↓ 이동 · 클릭 열기 · 길게 닫기" + side("←→ 대화");
}

function resetJoystickContext() {
    rearmJoystick();
    selectJoystick(foreground && !editing && panel === "tools" && !activeTool ? joystickControls()[0] ?? null : null);
    syncJoystickHints();
}

function syncJoystickEnvironment() {
    const focused = document.activeElement;
    if (composing && composing !== focused) composing = null;
    const nextEditing = Boolean(composing) || isEditable(focused);
    const nextForeground = !suspended && !document.hidden && document.hasFocus();
    if (nextEditing === editing && nextForeground === foreground) return;
    editing = nextEditing;
    foreground = nextForeground;
    resetJoystickContext();
}

function moveChatJoystick(controls, step) {
    const index = controls.indexOf(joystickSelection);
    if (index >= 0) {
        const next = controls[index + step];
        if (next) selectJoystick(next);
        else if (step < 0) {
            selectJoystick(null);
            scrollByStep(chatHistory, step);
        }
    } else if (!scrollByStep(chatHistory, step) && step > 0) {
        selectJoystick(controls[0] ?? null);
    }
}

function handleJoystick(event, client) {
    syncJoystickEnvironment();
    if (!foreground || editing || !online || stateWrite) return;
    const action = joystickAction(event, state, contextEpoch, lastJoystickSeq);
    if (!action) return;
    lastJoystickSeq = event.seq;
    desk.setAttribute("data-joystick-navigation", "");
    const side = sideAction(action, panel, activeTool);
    if (side) {
        if (side.panel) showPanel(side.panel);
        else if (side.theme && state.activity === "idle") {
            const themes = Array.from(themeChoice.options, option => option.value);
            rearmJoystick();
            changeSettings({theme: stepChoice(themes, state.theme, side.theme)}, event.generation);
        }
        return;
    }
    const step = action === "previous" ? -1 : action === "next" ? 1 : 0;
    if (panel === "none") {
        if (action === "back") showPanel("tools");
        else if (state.activity === "idle" && step) {
            selectCharacter(stepChoice(characterOrder, state.stage_character || state.character_id, step), event.generation);
        } else if (state.activity === "idle" && action === "activate") {
            void request("/api/devices/favorite", {generation: event.generation, client, context_epoch: contextEpoch},
                {signal: AbortSignal.timeout(2500)}).then(refresh).catch(() => {});
        }
        return;
    }
    if (action === "back") {
        if (panel === "tools" && activeTool) showToolMenu();
        else showPanel("none");
        return;
    }
    if (panel === "tools" && activeTool === "timer") {
        const control = modules.tools?.instance?.joystickCountdown?.(action);
        if (control) selectJoystick(control);
        return;
    }
    const controls = joystickControls();
    if (step) {
        if (panel === "chat") moveChatJoystick(controls, step);
        else if (activeTool) selectJoystick(stepPanel(toolsScroll, controls, joystickSelection, step));
        else {
            selectJoystick(stepChoice(controls, joystickSelection, step));
            joystickSelection?.scrollIntoView({block: "nearest", inline: "nearest"});
        }
    } else if (controls.includes(joystickSelection) && isInView(joystickSelection, panel === "chat" ? chatPanel : toolsScroll)) {
        if (panel === "tools" && !activeTool) useMenuButton(joystickSelection, true);
        else if (joystickSelection.matches("select")) {
            const options = Array.from(joystickSelection.options).filter(option => !option.hidden && !option.matches(":disabled"));
            const next = stepChoice(options, joystickSelection.selectedOptions[0], 1);
            if (next) {
                joystickSelection.selectedIndex = next.index;
                joystickSelection.dispatchEvent(new Event("change", {bubbles: true}));
            }
        } else joystickSelection.click();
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
    stage?.pause(suspended || document.hidden || musicStageActive);
}

function startStage() {
    if (!mountStage || stage || ended || suspended) return;
    stage = mountStage(stageSlot, {interactive: true, context});
    if (state) stage.update(state);
    pauseStage();
    hand?.sync();
}

async function runStageAction(action) {
    if (panel === "tools") showPanel("none");
    hand?.resetPointer();
    if (Object.hasOwn(actionThemes, action)) {
        changeSettings({theme: actionThemes[action]});
        return;
    }
    try {
        if (!stage?.deskAction || await stage.deskAction(action) === false) throw new Error("Stage unavailable");
        showError("");
    } catch {
        showError("무대에서 이 동작을 실행하지 못했습니다.");
    }
}

characterChoice.addEventListener("change", () => selectCharacter(characterChoice.value));
themeChoice.addEventListener("change", () => changeSettings({theme: themeChoice.value}));
animationChoice.addEventListener("click", () => changeSettings({animation: !state.animation}));
chatButton.addEventListener("click", () => showPanel(panel === "chat" ? "none" : "chat"));
toolsButton.addEventListener("click", () => showPanel(panel === "tools" ? "none" : "tools"));
element("collapse-chat").addEventListener("click", () => showPanel("none"));
element("collapse-tools").addEventListener("click", () => showPanel("none"));
element("light-advice-adjust").addEventListener("click", () => {
    lightMessage.textContent = "";
    void openTool("lighting");
});
element("light-advice-dismiss").addEventListener("click", () => {
    lightMessage.textContent = "";
    syncLightAdvice();
    toolsButton.focus({preventScroll: true});
});
backButton.addEventListener("click", showToolMenu);
toolsList.addEventListener("click", (event) => useMenuButton(event.target.closest("button")));
shortcuts.addEventListener("click", (event) => {
    const button = event.target.closest("button");
    if (button?.dataset.dockTool) void openTool(button.dataset.dockTool);
    if (button?.dataset.dockAction) void runStageAction(button.dataset.dockAction);
});
window.addEventListener("pocket-pi:open-study", () => { if (!suspended) void openTool("study"); });
window.addEventListener("pocket-pi:light-advice", (event) => {
    const message = event.detail?.message;
    if (typeof message !== "string" || !message.trim()) return;
    lightMessage.textContent = message.trim().slice(0, 160);
    syncLightAdvice();
});
window.addEventListener("resize", resize);
window.addEventListener("pocket-pi:ambient", syncAmbientMood);
window.visualViewport?.addEventListener("resize", resize);
for (const event of ["keydown", "pointerdown"]) {
    document.addEventListener(event, () => desk.removeAttribute("data-joystick-navigation"), {capture: true});
}
document.addEventListener("focusin", (event) => {
    syncJoystickEnvironment();
    if (foreground && !editing && joystickControls().includes(event.target)) selectJoystick(event.target);
});
document.addEventListener("focusout", () => queueMicrotask(syncJoystickEnvironment));
document.addEventListener("compositionstart", (event) => { composing = event.target; syncJoystickEnvironment(); });
document.addEventListener("compositionend", () => { composing = null; syncJoystickEnvironment(); });
window.addEventListener("focus", syncJoystickEnvironment);
window.addEventListener("blur", syncJoystickEnvironment);
document.addEventListener("visibilitychange", () => {
    syncJoystickEnvironment();
    hand?.sync();
    pauseStage();
    if (document.hidden) ambient.update(null);
    else if (!suspended) void refresh();
});

const polling = window.setInterval(() => { if (!document.hidden && !suspended) void refresh(); }, 750);
window.addEventListener("pagehide", (event) => {
    suspended = true;
    syncJoystickEnvironment();
    hand?.sync();
    ambient.update(null);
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
    syncJoystickEnvironment();
    resize();
    startStage();
    void refresh();
});

resize();
void refresh();
void Promise.all([import("../hand/control.mjs"), import("../hand/menu.mjs")]).then(([{mountHandControls}, {handMenu}]) => {
    if (ended) return;
    hand = mountHandControls({
        toggle: element("hand-toggle"), status: element("hand-status"), cursor: element("hand-cursor"),
        video: element("hand-camera"), menu: handMenu(desk),
        getStage: () => online && !studyCameraActive && !suspended && !ended && !document.hidden &&
            typeof stage?.handDrag === "function" ? stage : null,
    });
}).catch(() => {});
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
