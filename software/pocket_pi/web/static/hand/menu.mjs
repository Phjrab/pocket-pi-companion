// Use the real topmost DOM button and its existing click handler.
const choices = [
    ".desk-dock button", ".desk-panel-head button", ".tools-list button",
    "#tools-slot button[type=button]", "#hand-toggle",
    "[data-study=settings]", "[data-study=models] button", "[data-study=example]",
].join(",");

export function handMenu(desk) {
    const doc = desk.ownerDocument;
    let highlighted, edge, since;
    function highlight(button) {
        if (button === highlighted) return;
        highlighted?.removeAttribute("data-hand-target");
        highlighted = button;
        button?.setAttribute("data-hand-target", "");
    }
    function clear() {
        highlight(null);
        edge = null;
    }
    return {clear, locate(point, now) {
        const box = desk.getBoundingClientRect();
        const x = box.left + point.x * (box.width - 1), y = box.top + point.y * (box.height - 1);
        const top = doc.elementFromPoint(x, y);
        const button = top?.closest(choices);
        const enabled = button && desk.contains(button) && !button.matches(":disabled, [aria-disabled=true]") ? button : null;
        const scroll = top?.closest(".tools-scroll");
        let direction = 0;
        if (scroll && point.phase === "hover") {
            const rect = scroll.getBoundingClientRect();
            if (y - rect.top < 24 && scroll.scrollTop > 1) direction = -1;
            if (rect.bottom - y < 24 && scroll.scrollTop + scroll.clientHeight < scroll.scrollHeight - 1) direction = 1;
        }
        if (!direction) edge = null;
        else if (edge !== direction) { edge = direction; since = now; }
        else if (now - since >= 400) scroll.scrollTop += direction * 22;
        const armed = enabled && enabled === highlighted;
        highlight(enabled);
        return {button: enabled, armed, onStage: desk.dataset.panel === "none" && Boolean(top?.closest("#character-stage"))};
    }};
}
