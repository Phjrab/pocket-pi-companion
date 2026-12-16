import {companionSeat, fitScene, isSeason, sceneWidth, sceneHeight} from "./season-layout.mjs";
import {ambientIdleMood, isAmbientLevel, treePalette} from "../static/characters/ambient-visuals.mjs";
import {canvasHit, spriteHit} from "../static/characters/placement-geometry.mjs";

const protocol = "pocket-pi-desk-mate-exhibit";
const surface = document.getElementById("surface");
const grid = document.getElementById("grid");
const room = document.getElementById("room");
const canvas = document.getElementById("companion");
const text = document.getElementById("text-art");
const winterCanvas = document.getElementById("winter");
const status = document.getElementById("status");
const winterScreen = winterCanvas.getContext("2d");
const sample = document.createElement("canvas");
sample.width = 96;
sample.height = 62;
const raster = sample.getContext("2d", {willReadFrequently: true});
const ramp = ".,:;+*ox%#@";
const drifts = Array.from({length: 96 * 62}, (_, index) => {
    const value = Math.sin(index * 127.1 + 311.7) * 43758.5453;
    return value - Math.floor(value);
});
const labels = new Map([
    ["robot", "로봇"], ["astronaut", "우주인"], ["sprout", "새싹"], ["cat", "살구 고양이"],
    ["rabbit", "딸기 토끼"], ["bear", "꿀밤 곰"], ["penguin", "빙하 펭귄"],
]);
const animatedPets = new Set(["robot", "astronaut", "sprout"]);
const photos = new Set(["attic", "garden", "seaside", "christmas"]);
const resting = new Set(["sleep", "sleeping", "dark"]);
const reduced = matchMedia("(prefers-reduced-motion: reduce)");
let data, model, staticDraw, drawWinterTree, winter;
let frame, recentDraw = -Infinity, drag, turnOffset = 0, ambient = null;
let petSignature = "", seasonSignature = "";
let latestSeat, placedSeat;

function send(fields) {
    window.parent.postMessage({protocol, ...fields}, location.origin);
}

function isActive() {
    return Boolean(data?.active && !document.hidden);
}

function modelLayout(seat) {
    latestSeat = seat;
    const {x, y, width} = placedSeat ?? seat;
    const dx = (x - 48 * 7) * 100 / sceneWidth;
    const dy = (y - 54.5 * 10) * 100 / sceneHeight;
    canvas.style.transform = `translate(${dx}%, ${dy}%) scale(${width / (52 * 7)})`;
    text.style.transform = `translate(${dx}%, ${dy * 62 / 54.5}%) scale(${width / (52 * 7)})`;
}

function rasterizeWinter(palette) {
    const pixels = raster.getImageData(0, 0, 96, 62).data;
    winterScreen.clearRect(0, 0, sceneWidth, sceneHeight);
    winterScreen.font = '11px "Cascadia Mono", Consolas, monospace';
    winterScreen.textBaseline = "top";
    for (const [index, drift] of drifts.entries()) {
        const offset = index * 4;
        const alpha = pixels[offset + 3];
        if (alpha < 44) continue;
        let red = pixels[offset], green = pixels[offset + 1], blue = pixels[offset + 2];
        if (palette) {
            const color = palette(red, green, blue);
            red = color >> 16;
            green = (color >> 8) & 255;
            blue = color & 255;
        }
        const tone = Math.min(1, (.22 * red + .67 * green + .11 * blue) * (.67 + .42 * drift) / 255);
        winterScreen.fillStyle = `rgba(${red}, ${green}, ${blue}, ${alpha / 255})`;
        winterScreen.fillText(ramp[Math.floor(tone * (ramp.length - 1))], index % 96 * 7, Math.floor(index / 96) * 10);
    }
}

function drawSeason(now, updateLayout = true) {
    frame = null;
    if (!isActive() || !isSeason(data.theme)) return;
    const animated = data.animation && !reduced.matches;
    if (now - recentDraw >= 42 || !animated) {
        const when = performance.timeOrigin + now;
        const elapsed = Math.max(0, when - data.started) / 1000;
        const time = (animated ? elapsed : 0) + turnOffset / .45;
        const lit = !data.starAt || when >= data.starAt;
        const growth = !animated || !data.event ? 1 : Math.min(1, elapsed /
            (data.starAt ? Math.max(1.15, (data.starAt - data.started) / 1000) : 3));
        raster.clearRect(0, 0, 96, 62);
        if (data.theme === "evergreen") drawWinterTree(raster, time, growth, lit, ambient !== "bright");
        else winter(raster, time, growth);
        rasterizeWinter(data.theme === "evergreen" ? treePalette(ambient) : undefined);
        if (updateLayout) {
            const seat = companionSeat(data.theme, time);
            modelLayout(seat);
            if (!data.pet) send({type: "layout", theme: data.theme, seat});
        }
        recentDraw = now;
    }
    if (animated) frame = requestAnimationFrame(drawSeason);
}

function draw() {
    if (!model || !data) return;
    if (!isActive()) {
        model.hide();
        text.hidden = winterCanvas.hidden = true;
        cancelAnimationFrame(frame);
        frame = drag = null;
        petSignature = "";
        return;
    }
    const {pet, theme, animation, started, event} = data;
    const season = isSeason(theme);
    surface.dataset.scene = theme;
    surface.dataset.pet = pet || "";
    surface.toggleAttribute("data-winter", season);
    room.hidden = !photos.has(theme);
    if (!room.hidden && room.dataset.theme !== theme) {
        room.dataset.theme = theme;
        room.src = new URL(`../characters/chiikawa/reference-stage/themes/${theme}.webp`, location.href);
    }
    const nextSeason = JSON.stringify([theme, started, animation, event]);
    if (season && seasonSignature !== nextSeason) {
        recentDraw = -Infinity;
        turnOffset = 0;
        if (frame !== null) cancelAnimationFrame(frame);
        frame = null;
    }
    seasonSignature = nextSeason;
    winterCanvas.hidden = !season;
    if (season && frame == null) frame = requestAnimationFrame(drawSeason);
    if (!season) {
        cancelAnimationFrame(frame);
        frame = null;
        latestSeat = placedSeat = null;
        canvas.style.transform = text.style.transform = "";
    }
    drawPet();
}

function petMood() {
    if (resting.has(data.activity)) return "sleepy";
    if (data.activity !== "idle") return "idle";
    if (data.emotion === "happy" || data.emotion === "sleepy") return data.emotion;
    return ambientIdleMood(data, ambient) ?? "idle";
}

function drawPet() {
    const {pet, theme, animation, replay, preference} = data;
    const base = isSeason(theme) || preference === "auto" ? "neutral" : theme;
    const mood = petMood();
    const lighting = mood === "sleepy" ? "evening" : mood === "happy" ? "morning" : base;
    const pose = mood === "sleepy" ? "sleep" : mood === "happy" ? "greeting" : null;
    const nextPet = JSON.stringify([pet, base, mood, animation, replay]);
    if (petSignature === nextPet) return;
    if (pet !== draw.pet && animatedPets.has(pet)) canvas.getContext("2d").clearRect(0, 0, canvas.width, canvas.height);
    const rebuild = animation && (petSignature === "" || pet !== draw.pet || replay !== draw.replay);
    petSignature = nextPet;
    draw.pet = pet;
    draw.replay = replay;
    surface.dataset.petLighting = lighting;
    surface.dataset.petMood = mood;
    if (animatedPets.has(pet)) {
        text.hidden = true;
        canvas.setAttribute("aria-label", labels.get(pet));
        model.show(pose ?? "idle", pet, rebuild, rebuild, lighting === "evening" ? "evening" : "neutral");
    } else {
        model.hide();
        text.hidden = !labels.has(pet);
        if (!text.hidden) {
            text.setAttribute("aria-label", labels.get(pet));
            staticDraw(text.firstElementChild, pose ?? (base === "evening" ? "sleep" : base === "morning" ? "morning" : "idle"),
                       pet, rebuild);
        }
    }
}

function setAmbient(level) {
    if (!isAmbientLevel(level) || ambient === level) return;
    ambient = level;
    if (level === null) delete surface.dataset.treeAmbient;
    else surface.dataset.treeAmbient = level;
    if (!model || !isActive()) return;
    if (data.theme === "evergreen" && frame == null) drawSeason(performance.now(), false);
    if (data.pet) drawPet();
}

function resize() {
    const {scale} = fitScene(innerWidth, innerHeight);
    grid.style.width = sceneWidth * scale + "px";
    grid.style.height = sceneHeight * scale + "px";
}

window.addEventListener("message", event => {
    if (event.origin !== location.origin || event.source !== window.parent || event.source === window ||
        event.data?.protocol !== protocol) return;
    if (event.data.type === "ambient") {
        setAmbient(event.data.level);
        return;
    }
    if (!event.data.state) return;
    data = event.data.state;
    draw();
});
window.addEventListener("resize", resize);
document.addEventListener("visibilitychange", draw);
window.addEventListener("pagehide", () => { if (data) data.active = false; draw(); }, {once: true});
winterCanvas.addEventListener("pointerdown", event => {
    if (data?.theme !== "evergreen" || !event.isPrimary || event.button !== 0) return;
    drag = {id: event.pointerId, x: event.clientX};
    winterCanvas.setPointerCapture(event.pointerId);
});
winterCanvas.addEventListener("pointermove", event => {
    if (drag?.id !== event.pointerId) return;
    turnOffset += (event.clientX - drag.x) * 5 / Math.max(1, winterCanvas.clientWidth);
    drag.x = event.clientX;
    if (frame == null) frame = requestAnimationFrame(drawSeason);
});
for (const type of ["lostpointercapture", "pointercancel", "pointerup"]) {
    winterCanvas.addEventListener(type, () => { drag = null; });
}

try {
    const [stageModule, treeModule, staticModule] = await Promise.all([
        import("./season-renderer.mjs"), import("./ambient-winter-tree.mjs"), import("./character.mjs"),
    ]);
    model = stageModule.createCharacterStage(canvas, canvas, () => data?.animation !== false);
    ({winter} = stageModule);
    ({drawWinterTree} = treeModule);
    staticDraw = staticModule.drawCharacter;
    window.pocketPiExhibitPlacement = {
        hit(pet, x, y) {
            if (!isActive() || data.pet !== pet) return null;
            return animatedPets.has(pet) ? canvasHit(canvas, x, y) : spriteHit(text, x, y);
        },
        move(x, y) {
            placedSeat = x || y ? placedSeat ?? latestSeat : null;
            canvas.style.translate = text.style.translate = x || y ? `${x}px ${y}px` : "";
            if (latestSeat) modelLayout(latestSeat);
        },
    };
    resize();
    surface.hidden = false;
    status.hidden = true;
    draw();
    send({type: "ready"});
} catch {
    status.textContent = "검증된 Desk Mate 무대 원본을 확인할 수 없습니다.";
    send({type: "error"});
}
