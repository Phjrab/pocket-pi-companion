import {strict as assert} from "node:assert";
import {test} from "node:test";
import {actionControls, isInView, joystickAction, sideAction, stepChoice, stepPanel} from "../pocket_pi/web/static/ui/joystick.mjs";

test("only current, ordered joystick events resolve to a screen action", () => {
    const state = {session_id: "desk", generation: 3};
    const event = {type: "joystick", ...state, context_epoch: 7, seq: 42, value: {action: "activate", input_seq: 12}};
    assert.equal(joystickAction(event, state, 7, 41), "activate");
    assert.equal(joystickAction(event, state, 7, 42), null);
    assert.equal(joystickAction(event, state, 8, 41), null);
    assert.equal(joystickAction(event, {...state, generation: 4}, 7, 41), null);
    assert.equal(joystickAction(event, {...state, session_id: "other"}, 7, 41), null);
    assert.equal(joystickAction({...event, value: {action: "activate"}}, state, 7, 41), null);
    assert.equal(joystickAction({...event, value: {...event.value, action: "submit"}}, state, 7, 41), null);
    assert.equal(joystickAction({...event, value: {...event.value, action: "left"}}, state, 7, 41), "left");
});

test("horizontal pushes switch characters at home and panels in the menu", () => {
    assert.deepEqual(sideAction("right", "none", null), {character: 1});
    assert.deepEqual(sideAction("left", "none", null), {character: -1});
    assert.deepEqual(sideAction("left", "chat", null), {panel: "tools"});
    assert.deepEqual(sideAction("right", "tools", null), {panel: "chat"});
    assert.deepEqual(sideAction("right", "tools", "timer"), {});
    assert.equal(sideAction("next", "none", null), null);
});

test("choice order wraps in both directions and follows the supplied controls", () => {
    const choices = ["chiikawa", "hachiware", "usagi", "robot"];
    assert.equal(stepChoice(choices, "usagi", 1), "robot");
    assert.equal(stepChoice(choices, "robot", 1), "chiikawa");
    assert.equal(stepChoice(choices, "chiikawa", -1), "robot");
    assert.equal(stepChoice(choices, null, -1), "robot");
    assert.equal(stepChoice([], null, 1), null);
});

test("closed details, hidden panels and unavailable controls cannot be activated", () => {
    const control = ({disabled = false, hidden = false, hasRect = true, details = null} = {}) => ({
        closest: (query) => query.startsWith("details") ? details : hidden ? {} : null,
        matches: () => disabled,
        getClientRects: () => hasRect ? [{}] : [],
    });
    const details = {};
    const summary = control({details});
    details.firstElementChild = summary;
    const solve = control();
    const buttons = [control({disabled: true}), control({hidden: true}), control({hasRect: false}),
        summary, control({details}), solve];
    assert.deepEqual(actionControls({querySelectorAll: () => buttons}, "button, summary"), [summary, solve]);
});

test("a distant panel action is only selected after scrolling the intervening content", () => {
    const bounds = (top, bottom) => ({top, bottom, left: 0, right: 100});
    let scrollTop = 0;
    const scroll = {
        clientHeight: 100,
        get scrollTop() { return scrollTop; },
        set scrollTop(top) { scrollTop = Math.max(0, Math.min(top, 170)); },
        getBoundingClientRect: () => bounds(0, 100),
    };
    const control = (top) => ({
        getBoundingClientRect: () => bounds(top - scrollTop, top + 20 - scrollTop),
        scrollIntoView: () => {},
    });
    const start = control(20), solve = control(240);
    const buttons = [start, solve];
    assert.equal(stepPanel(scroll, buttons, null, 1), start);
    assert.equal(stepPanel(scroll, buttons, start, 1), null);
    assert.equal(isInView(solve, scroll), false);
    assert.equal(stepPanel(scroll, buttons, null, 1), null);
    assert.equal(stepPanel(scroll, buttons, null, 1), solve);
    assert.equal(isInView(solve, scroll), true);
});
