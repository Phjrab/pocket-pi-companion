const protocol = "pocket-pi-desk-mate-exhibit";
const pet = document.getElementById("pet");
const scene = document.getElementById("scene");
const surface = document.getElementById("surface");
const canvas = document.getElementById("companion");
const winterCanvas = document.getElementById("winter");
const status = document.getElementById("status");
let active = false;
let stage, winter;

function draw() {
    if (!stage) return;
    if (!active || document.hidden) {
        stage.hide();
        winter.hide();
        return;
    }
    const background = scene.value;
    const snowy = background === "evergreen" || background === "tree";
    surface.dataset.scene = background;
    surface.toggleAttribute("data-winter", snowy);
    canvas.setAttribute("aria-label", pet.selectedOptions[0].textContent);
    stage.show("idle", pet.value, false, false, snowy ? "neutral" : background);
    if (snowy) winter.show(background, pet.value, false, false);
    else winter.hide();
}

window.addEventListener("message", event => {
    if (event.origin !== location.origin || event.source !== window.parent || event.source === window ||
        event.data?.protocol !== protocol || typeof event.data.active !== "boolean") return;
    if (active !== event.data.active) {
        active = event.data.active;
        draw();
    }
});
document.addEventListener("visibilitychange", draw);
window.addEventListener("pagehide", () => { active = false; draw(); }, {once: true});
pet.addEventListener("change", draw);
scene.addEventListener("change", draw);

try {
    const {createCharacterStage} = await import("./character-stage.mjs");
    stage = createCharacterStage(canvas, canvas);
    winter = createCharacterStage(winterCanvas, winterCanvas);
    document.getElementById("choices").hidden = false;
    surface.hidden = false;
    status.hidden = true;
    draw();
} catch {
    status.textContent = "검증된 Desk Mate 전시 원본을 확인할 수 없습니다.";
}
