// Match the live sensor lifetimes in hardware/input.py.
const lightLifetime = 2_000;
const climateLifetime = 12_000;
const lightLabels = {dark: "어두움", normal: "보통", bright: "밝음"};
const number = new Intl.NumberFormat("ko-KR", {maximumFractionDigits: 1});
const inRange = (value, min, max) => Number.isFinite(value) && value >= min && value <= max;

export function lightBandLabel(level) {
    return Object.hasOwn(lightLabels, level) ? lightLabels[level] : null;
}

function expiry(reading, type, lifetime, now, requestTime) {
    if (reading?.state !== "ready" || reading.source !== "hardware" || reading.type !== type ||
        !inRange(reading.age_ms, 0, lifetime)) return now;
    return now + lifetime - reading.age_ms - requestTime;
}

export function ambientReadings(status, now, requestTime) {
    if (status?.mode !== "live" || status.error) return {light: null, climate: null};
    const ldr = status.readings?.light_relative;
    const dht11 = status.readings?.climate;
    const lightExpiry = expiry(ldr, "light_relative", lightLifetime, now, requestTime);
    const climateExpiry = expiry(dht11, "climate", climateLifetime, now, requestTime);
    const temperature = dht11?.data?.temperature_c;
    const humidity = dht11?.data?.humidity_percent;
    const light = lightExpiry > now && inRange(ldr.calibrated_percent, 0, 100) && lightBandLabel(ldr.light_band)
        ? {level: ldr.light_band, expires: lightExpiry} : null;
    const climate = climateExpiry > now && Number.isFinite(temperature) && inRange(humidity, 0, 100)
        ? {temperature, humidity, expires: climateExpiry} : null;
    return {light, climate};
}

export function mountAmbient(element) {
    const doc = element.ownerDocument;
    const host = doc.defaultView;
    const brightness = element.querySelector("[data-environment-light]");
    const temperature = element.querySelector("[data-environment-temperature]");
    const humidity = element.querySelector("[data-environment-humidity]");
    let light, climate, timer;
    let level = null;

    function write(field, text) {
        if (field.textContent !== text) field.textContent = text;
    }

    function render() {
        host.clearTimeout(timer);
        const now = host.performance.now();
        if (light?.expires <= now) light = null;
        if (climate?.expires <= now) climate = null;
        const next = light?.level ?? null;
        write(brightness, lightBandLabel(next) ?? "—");
        write(temperature, climate ? `${number.format(climate.temperature)} °C` : "—");
        write(humidity, climate ? `${number.format(climate.humidity)}%` : "—");
        if (next !== level) {
            level = next;
            if (level === null) delete doc.documentElement.dataset.ambient;
            else doc.documentElement.dataset.ambient = level;
            host.dispatchEvent(new host.CustomEvent("pocket-pi:ambient", {detail: {level}}));
        }
        const expires = Math.min(light?.expires ?? Infinity, climate?.expires ?? Infinity);
        if (Number.isFinite(expires)) timer = host.setTimeout(render, Math.ceil(expires - now));
    }

    return {
        update(status, requestTime = 0) {
            ({light, climate} = ambientReadings(status, host.performance.now(), requestTime));
            render();
        },
    };
}
