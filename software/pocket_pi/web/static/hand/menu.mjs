// Hand clicks target the same enabled controls and handlers as mouse clicks.
const controls = "a[href], button, select, textarea, summary, input:not([type=file]):not([type=hidden])";

export function handMenu(desk) {
    const doc = desk.ownerDocument;
    let highlighted, edge, scrollElement, since, edgeX, edgeY, picker, source, slider;

    function highlight(control) {
        if (control === highlighted) return;
        highlighted?.removeAttribute("data-hand-target");
        highlighted = control;
        control?.setAttribute("data-hand-target", "");
    }
    function clear() {
        highlight(null);
        edge = scrollElement = slider = null;
    }
    function closePicker() {
        picker?.remove();
        picker = source = null;
        clear();
    }
    function openPicker(control) {
        closePicker();
        source = control;
        picker = doc.createElement("div");
        picker.className = "hand-picker";
        const box = doc.createElement("div");
        box.className = "hand-picker-list";
        box.setAttribute("role", "group");
        box.setAttribute("aria-label", control.labels?.[0]?.textContent.trim() || "선택");
        function add(text, action) {
            const button = doc.createElement("button");
            button.type = "button";
            button.className = "desk-button";
            button.textContent = text;
            button.onclick = action;
            box.append(button);
            return button;
        }
        if (control.matches("select")) {
            for (const option of control.options) {
                if (option.hidden || option.parentElement.hidden) continue;
                const button = add(option.label, () => {
                    if (!control.disabled && !option.matches(":disabled") && !option.selected) {
                        control.selectedIndex = option.index;
                        control.dispatchEvent(new Event("input", {bubbles: true}));
                        control.dispatchEvent(new Event("change", {bubbles: true}));
                    }
                    closePicker();
                });
                button.dataset.handOption = option.value;
                button.disabled = option.matches(":disabled");
                button.setAttribute("aria-pressed", String(option.selected));
            }
        } else {
            const output = doc.createElement("output");
            output.textContent = control.value;
            box.append(output);
            for (const delta of [-1, 1]) add(delta < 0 ? "−" : "+", () => {
                if (delta < 0) control.stepDown(); else control.stepUp();
                output.textContent = control.value;
                control.dispatchEvent(new Event("input", {bubbles: true}));
                control.dispatchEvent(new Event("change", {bubbles: true}));
            });
        }
        add("닫기", closePicker);
        picker.append(box);
        picker.onclick = e => { if (e.target === picker) closePicker(); };
        picker.onkeydown = e => { if (e.key === "Escape") closePicker(); };
        desk.append(picker);
        box.querySelector("[aria-pressed=true], button:not(:disabled)")?.focus({preventScroll: true});
    }
    function setSlider(input, x) {
        const box = input.getBoundingClientRect();
        const fraction = Math.max(0, Math.min(1, (x - box.left) / box.width));
        const min = Number(input.min || 0), max = Number(input.max || 100);
        const old = input.value;
        input.value = String(min + fraction * (max - min));
        if (input.value !== old) {
            input.dispatchEvent(new Event("input", {bubbles: true}));
            input.dispatchEvent(new Event("change", {bubbles: true}));
        }
    }
    function activate(control, x) {
        if (control.matches("select, input[type=number]")) openPicker(control);
        else if (control.matches("input[type=range]")) {
            slider = control;
            setSlider(control, x);
        } else if (control.matches("textarea, input:not([type=checkbox]):not([type=radio])")) control.focus();
        else control.click();
    }
    function locate(point, now) {
        if (picker && (!source.isConnected || !source.getClientRects().length || source.disabled)) closePicker();
        const box = desk.getBoundingClientRect();
        const x = box.left + point.x * (box.width - 1), y = box.top + point.y * (box.height - 1);
        if (slider && point.phase === "drag" && slider.isConnected && !slider.disabled) setSlider(slider, x);
        if (point.phase !== "drag") slider = null;
        const top = doc.elementFromPoint(x, y);
        const control = top?.closest(controls) ?? top?.closest("label")?.control;
        let enabled = control && control.matches(controls) && desk.contains(control) && !control.matches(":disabled, [aria-disabled=true]") ? control : null;
        if (picker && !picker.contains(enabled)) enabled = top === picker ? picker : null;
        const scroll = top?.closest(".tools-scroll, .chat-history, .dock-shortcuts, .hand-picker-list, .hand-guide-list");
        const horizontal = scroll?.matches(".dock-shortcuts");
        let direction = 0;
        if (scroll && point.phase === "hover") {
            const rect = scroll.getBoundingClientRect();
            const pos = horizontal ? x : y, start = horizontal ? rect.left : rect.top, end = horizontal ? rect.right : rect.bottom;
            const offset = horizontal ? scroll.scrollLeft : scroll.scrollTop;
            const remaining = horizontal ? scroll.scrollWidth - scroll.clientWidth : scroll.scrollHeight - scroll.clientHeight;
            if (pos - start < 24 && offset > 1) direction = -1;
            if (end - pos < 24 && offset < remaining - 1) direction = 1;
        }
        if (!direction) edge = null;
        else if (edge !== direction || scrollElement !== scroll || Math.hypot(x - edgeX, y - edgeY) > 12) {
            edge = direction;
            scrollElement = scroll;
            edgeX = x;
            edgeY = y;
            since = now;
        }
        else if (now - since >= 400) scroll.scrollBy(horizontal ? direction * 22 : 0, horizontal ? 0 : direction * 22);
        const armed = enabled && enabled === highlighted;
        highlight(enabled);
        return {button: enabled, armed, x, onStage: !picker && desk.dataset.panel === "none" && Boolean(top?.closest("#character-stage"))};
    }
    return {clear, reset: closePicker, locate, activate};
}
