// Self-test steps and their pass rules. Pure functions so node tests can check them.
export const LDR_DELTA = 300;
export const AXIS_LOW = 100;
export const AXIS_HIGH = 923;

// device: the profile entry that must be enabled; kind: how the step passes.
export const STEPS = [
    {id: "ldr", device: "adc", kind: "auto", title: "빛 센서 (LDR)",
        prompt: `시작을 누른 뒤 LDR을 손으로 가렸다가 떼세요. raw 값이 ${LDR_DELTA} 이상 변하면 통과예요.`},
    {id: "buzzer", device: "buzzer", kind: "confirm", title: "부저", output: "buzzer",
        prompt: "소리 내기를 누르면 부저가 차례로 울려요. 소리가 들렸나요?"},
    {id: "led", device: "led", kind: "confirm", title: "LED", output: "led",
        prompt: "켜기를 누르면 LED가 4초 동안 켜져요. LED가 켜졌나요?"},
    {id: "oled", device: "oled", kind: "confirm", title: "OLED", output: "oled",
        prompt: "표시를 누르면 OLED에 4초 동안 체크무늬가 나와요. 체크무늬가 보이나요?"},
    {id: "keypad", device: "keypad", kind: "auto", title: "키패드", prompt: "시작을 누른 뒤 16개 키를 차례로 누르세요."},
    {id: "joystick", device: "adc", kind: "auto", title: "조이스틱",
        prompt: "시작을 누른 뒤 조이스틱을 상하좌우 끝까지 밀었다가 놓으세요."},
    {id: "joystick_button", device: "joystick_button", kind: "auto", title: "스틱 버튼", prompt: "시작을 누른 뒤 조이스틱을 눌러 주세요."},
    {id: "question_button", device: "question_button", kind: "auto", title: "문제 버튼", prompt: "시작을 누른 뒤 문제 버튼을 눌러 주세요."},
    {id: "dht11", device: "dht11", kind: "auto", title: "온습도 (DHT11)", prompt: "최신 값이 12초 이내면 자동으로 통과해요."},
];

// The joystick step checks only the axes that report raw values.
export function joystickAxes(status) {
    const data = status?.joystick ?? {};
    const axes = ["x", "y"].filter(axis => Number.isInteger(data[`raw_${axis}`]) || status?.seen?.axes?.[axis]);
    return axes;
}

export function availability(step, status) {
    const hardware = status?.hardware?.[step.device];
    if (!hardware || hardware.state === "disabled") return {status: "DISABLED", detail: "프로필에 없음"};
    if (step.id === "ldr" && status.light_raw == null && !status.seen?.light) {
        return hardware.state === "ready" ? {status: "DISABLED", detail: "LDR 채널 없음"} : null;
    }
    return null;
}

// Result of an automatic step for one poll; null while still waiting.
export function evaluate(step, status) {
    const unavailable = availability(step, status);
    if (unavailable) return unavailable;
    const seen = status?.seen ?? {};
    switch (step.id) {
    case "ldr":
        return seen.light && seen.light.delta >= LDR_DELTA ?
            {status: "PASS", detail: `raw ${seen.light.min}–${seen.light.max} (변화 ${seen.light.delta})`} : null;
    case "keypad":
        return (seen.keys ?? []).length === 16 ? {status: "PASS", detail: "16/16 키"} : null;
    case "joystick": {
        const axes = joystickAxes(status);
        if (!axes.length) return null;
        const ranges = axes.map(axis => [axis, seen.axes?.[axis]]);
        const full = ranges.every(([, range]) => range && range.min <= AXIS_LOW && range.max >= AXIS_HIGH);
        return full ? {status: "PASS", detail: ranges.map(([axis, r]) => `${axis} ${r.min}–${r.max}`).join(", ")} : null;
    }
    case "joystick_button":
    case "question_button":
        return (seen.buttons ?? []).includes(step.id) ? {status: "PASS", detail: "눌림 감지"} : null;
    case "dht11":
        return status?.climate?.fresh ? {status: "PASS",
            detail: `${status.climate.data?.temperature_c}°C ${status.climate.data?.humidity_percent}% (${status.climate.age_ms}ms 전)`} : null;
    default:
        return null;
    }
}

// What is still missing for a waiting automatic step (shown live).
export function progress(step, status) {
    const seen = status?.seen ?? {};
    if (step.id === "ldr") return `현재 raw ${status?.light_raw ?? "–"}` + (seen.light ? `, 범위 ${seen.light.min}–${seen.light.max}` : "");
    if (step.id === "keypad") return `${(seen.keys ?? []).length}/16 키`;
    if (step.id === "joystick") {
        return joystickAxes(status).map(axis => {
            const range = seen.axes?.[axis];
            return `${axis}: ${range ? `${range.min}–${range.max}` : "–"}`;
        }).join(", ") || "축 값 없음";
    }
    if (step.id === "dht11") {
        const age = status?.climate?.age_ms;
        return age == null ? "값 없음" : `${Math.round(age / 1000)}초 전 값`;
    }
    return "";
}
