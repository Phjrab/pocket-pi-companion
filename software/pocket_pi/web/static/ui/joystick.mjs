const actions = new Set(["previous", "next", "left", "right", "activate", "back"]);

// What a horizontal push does: switch characters at home, switch panels in the menu.
export function sideAction(action, panel, activeTool) {
    if (action !== "left" && action !== "right") return null;
    const step = action === "left" ? -1 : 1;
    if (panel === "none") return {character: step};
    // A tool keeps the panel; leaving it stays on the long-press back action.
    if (panel === "tools" && activeTool) return {};
    return {panel: panel === "chat" ? "tools" : "chat"};
}

export function joystickAction(event, state, contextEpoch, lastSeq) {
    if (event.type !== "joystick" || !state || event.session_id !== state.session_id ||
        event.generation !== state.generation || event.context_epoch !== contextEpoch ||
        !Number.isSafeInteger(event.seq) || event.seq <= lastSeq ||
        !Number.isSafeInteger(event.value?.input_seq) || !actions.has(event.value.action)) return null;
    return event.value.action;
}

export function stepChoice(choices, current, step) {
    if (!choices.length) return null;
    const index = choices.indexOf(current);
    if (index < 0) return step > 0 ? choices[0] : choices.at(-1);
    return choices[(index + step + choices.length) % choices.length];
}

export function isEditable(element) {
    return Boolean(element?.isContentEditable || element?.matches(
        'textarea, select, input:not([type="button"], [type="submit"], [type="reset"], [type="checkbox"], [type="radio"], [type="file"], [type="range"], [type="hidden"])',
    ));
}

export function actionControls(root, selector) {
    return Array.from(root.querySelectorAll(selector)).filter((control) => {
        const closed = control.closest("details:not([open])");
        return !control.matches(":disabled, [aria-disabled='true']") &&
            !control.closest("[hidden], [inert]") && control.getClientRects().length &&
            (!closed || control === closed.firstElementChild);
    });
}

export function isInView(control, scroll) {
    if (!control) return false;
    const bounds = scroll.getBoundingClientRect();
    const target = control.getBoundingClientRect();
    const x = (target.left + target.right) / 2;
    const y = (target.top + target.bottom) / 2;
    return x >= bounds.left && x < bounds.right && y >= bounds.top && y < bounds.bottom;
}

export function scrollByStep(scroll, step) {
    const before = scroll.scrollTop;
    scroll.scrollTop += step * Math.max(48, Math.floor(scroll.clientHeight * .6));
    return scroll.scrollTop !== before;
}

export function stepPanel(scroll, controls, selected, step) {
    const index = controls.indexOf(selected);
    const viewport = scroll.getBoundingClientRect();
    const target = index >= 0 ? controls[index + step] : step > 0
        ? controls.find(control => control.getBoundingClientRect().bottom > viewport.top)
        : controls.findLast(control => control.getBoundingClientRect().top < viewport.bottom);
    if (isInView(target, scroll)) {
        target.scrollIntoView({block: "nearest", inline: "nearest"});
        return target;
    }
    if (scrollByStep(scroll, step)) {
        if (isInView(target, scroll)) return target;
        if (!isInView(selected, scroll)) return null;
    }
    return index >= 0 ? selected : null;
}
