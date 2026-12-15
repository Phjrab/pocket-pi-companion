import {openWebcam} from "../ui/webcam.mjs";

const SIDE = 64;
const STABLE_MS = 1250;
// Video elements already play at the track's native rate. The Pi preview
// fetches individual JPEGs, so give it a separate, bounded frame budget.
const PREVIEW_MS = 50;
const SAMPLE_MS = 250;
const RETRY_MS = 500;

export function imageFile(blob) {
    return new Promise((resolve, reject) => {
        const reader = new FileReader();
        reader.onload = () => resolve(reader.result);
        reader.onerror = () => reject(new Error("사진 파일을 읽을 수 없어요."));
        reader.readAsDataURL(blob);
    });
}

function encodeFrame(frame) {
    const width = frame.videoWidth ?? frame.naturalWidth ?? frame.width;
    const height = frame.videoHeight ?? frame.naturalHeight ?? frame.height;
    if (!width || !height) return Promise.reject(new Error("카메라 영상이 준비되지 않았어요."));
    const scale = Math.min(1, 1920 / Math.max(width, height));
    const canvas = Object.assign(document.createElement("canvas"), {
        width: Math.round(width * scale), height: Math.round(height * scale),
    });
    canvas.getContext("2d", { alpha: false }).drawImage(frame, 0, 0, canvas.width, canvas.height);
    return new Promise((resolve, reject) => {
        canvas.toBlob(blob => blob ? resolve(blob) : reject(new Error("사진을 촬영하지 못했어요.")), "image/jpeg", .92);
    });
}

export function stableFrame(previous, pixels) {
    let motion = 0;
    let edges = 0;
    let brightness = 0;
    for (let i = 0; i < pixels.length; i++) {
        if (previous) brightness += pixels[i] - previous[i];
        if (i >= SIDE && i % SIDE !== 0 &&
                Math.max(Math.abs(pixels[i] - pixels[i - 1]), Math.abs(pixels[i] - pixels[i - SIDE])) > 32) {
            edges++;
        }
    }
    if (!previous || edges < pixels.length * .035) return false;
    brightness /= pixels.length;
    for (let i = 0; i < pixels.length; i++) {
        motion += Math.abs(pixels[i] - previous[i] - brightness);
    }
    return motion / pixels.length < 6;
}

export function createStudyCamera({ video, image, status, onCapture, onChange, current, post, handStream }) {
    let active = null;
    let automatic = false;
    let sampleCanvas;

    function stop(message = "카메라 꺼짐") {
        const lease = active;
        active = null;
        if (lease) {
            clearTimeout(lease.timer);
            lease.abort.abort();
            lease.stream?.getTracks().forEach(track => track.stop());
            if (lease.server) {
                // A close may race with the start request, so release after it settles.
                const release = () => post("camera/stop", lease.params, { keepalive: true }).catch(() => {});
                void release();
                void lease.starting?.then(release, release);
            }
        }
        video.srcObject = null;
        video.hidden = image.hidden = true;
        image.removeAttribute("src");
        if (lease?.url) URL.revokeObjectURL(lease.url);
        status.textContent = message;
        onChange(false, false);
    }

    function owns(lease) {
        return lease === active && current(lease.scope);
    }

    async function capture(lease = active) {
        if (!lease?.frame || lease.capturing || !owns(lease)) return;
        lease.capturing = true;
        try {
            const blob = await encodeFrame(lease.frame);
            if (owns(lease)) {
                lease.captured = true;
                onCapture(blob);
            }
        } catch {
            if (owns(lease)) status.textContent = "사진을 촬영하지 못했어요. 다시 시도해 주세요.";
        } finally {
            lease.capturing = false;
        }
    }

    function consider(lease) {
        if (!automatic || lease.captured || lease.capturing) return;
        const now = performance.now();
        if (lease.anchor && now - lease.sampledAt < SAMPLE_MS) return;
        lease.sampledAt = now;
        sampleCanvas ??= Object.assign(document.createElement("canvas"), { width: SIDE, height: SIDE });
        const ctx = sampleCanvas.getContext("2d", { willReadFrequently: true, alpha: false });
        ctx.drawImage(lease.frame, 0, 0, SIDE, SIDE);
        const { data } = ctx.getImageData(0, 0, SIDE, SIDE);
        const gray = Uint8Array.from({ length: SIDE * SIDE }, (_, i) =>
            (data[i * 4] * 77 + data[i * 4 + 1] * 150 + data[i * 4 + 2] * 29) >> 8);
        if (!stableFrame(lease.anchor, gray)) {
            lease.anchor = gray;
            lease.stableSince = now;
            return;
        }
        if (now - lease.stableSince >= STABLE_MS) {
            lease.captured = true;
            void capture(lease);
        }
    }

    async function serverFrame(lease) {
        const params = new URLSearchParams(lease.params);
        const response = await fetch("/api/study/camera/frame?" + params, {
            cache: "no-store", signal: AbortSignal.any([lease.abort.signal, AbortSignal.timeout(3500)]),
        });
        if (!owns(lease)) return;
        if (response.status === 202 || response.status === 503) {
            if (lease.frame) onChange(true, false);
            lease.frame = lease.anchor = null;
            image.hidden = true;
            status.textContent = "웹캠 연결을 기다리는 중이에요.";
            return response.status === 503 ? RETRY_MS : PREVIEW_MS;
        }
        if (!response.ok) {
            const data = await response.json().catch(() => ({}));
            throw new Error(data.error || "서버 카메라 미리보기가 종료됐어요.");
        }
        const blob = await response.blob();
        if (!owns(lease)) return;
        const url = URL.createObjectURL(blob);
        const frame = new Image();
        try {
            frame.src = url;
            await frame.decode();
            if (!owns(lease)) return;
            image.src = url;
            image.hidden = false;
            if (lease.url) URL.revokeObjectURL(lease.url);
            lease.url = url;
            lease.frame = frame;
            if (status.textContent !== "서버 카메라 연결됨") status.textContent = "서버 카메라 연결됨";
            return PREVIEW_MS;
        } finally {
            if (lease.url !== url) URL.revokeObjectURL(url);
        }
    }

    async function poll(lease) {
        if (!owns(lease)) return;
        try {
            const started = performance.now();
            const hadFrame = Boolean(lease.frame);
            const budget = lease.server ? await serverFrame(lease) : SAMPLE_MS;
            if (!lease.server && video.readyState >= 2 && !video.paused) lease.frame = video;
            if (!owns(lease)) return;
            if (lease.frame) {
                if (!hadFrame) onChange(true, true);
                consider(lease);
            }
            // Only one fetch/decode in flight. Drop missed ticks instead of
            // queuing frames or sleeping for a full period after decoding.
            const delay = Math.max(0, budget - (performance.now() - started));
            lease.timer = setTimeout(() => poll(lease), delay);
        } catch (error) {
            if (owns(lease)) stop(error.name === "TimeoutError" ? "카메라 응답 시간이 초과됐어요." : error.message);
        }
    }

    async function connectBrowser(lease) {
        const stream = lease.shared ? handStream?.()?.clone() : await openWebcam(navigator.mediaDevices, {
            video: { facingMode: { ideal: "environment" }, width: { ideal: 1280 } }, audio: false,
        }, lease.abort.signal, () => { status.textContent = "웹캠 연결을 기다리는 중이에요."; });
        if (!stream) throw new Error("손동작 웹캠 연결을 확인해 주세요.");
        if (!owns(lease)) {
            stream.getTracks().forEach(track => track.stop());
            return;
        }
        lease.stream = stream;
        stream.getVideoTracks()[0].addEventListener("ended", async () => {
            if (!owns(lease)) return;
            lease.frame = lease.anchor = null;
            video.hidden = true;
            video.srcObject = null;
            onChange(true, false);
            status.textContent = "웹캠을 다시 연결하는 중이에요.";
            try {
                await connectBrowser(lease);
            } catch {
                if (owns(lease)) stop("웹캠 권한과 연결을 확인해 주세요.");
            }
        }, {once: true, signal: lease.abort.signal});
        video.srcObject = stream;
        await video.play();
        if (owns(lease)) {
            video.hidden = false;
            status.textContent = "웹캠 연결됨";
        }
    }

    async function start(source, scope, id) {
        if (active) return;
        if (source === "browser" && !navigator.mediaDevices?.getUserMedia) {
            stop("웹캠을 사용하려면 localhost 또는 HTTPS에서 열어 주세요.");
            return;
        }
        const lease = {
            scope, server: source === "server", shared: source === "hand", params: { generation: scope.generation, camera_id: id },
            abort: new AbortController(),
        };
        active = lease;
        status.textContent = "카메라 준비 중";
        onChange(true, false);
        try {
            if (lease.server) {
                lease.starting = post("camera/start", lease.params, { signal: AbortSignal.timeout(3500) });
                await lease.starting;
                lease.starting = null;
            } else {
                await connectBrowser(lease);
                if (!owns(lease)) return;
            }
            void poll(lease);
        } catch (error) {
            if (owns(lease)) stop(lease.server ? error.message : "웹캠 권한과 연결을 확인해 주세요.");
        }
    }

    return {
        start, stop, capture,
        auto(enabled) {
            automatic = enabled;
            if (active) {
                active.captured = false;
                active.anchor = null;
            }
        },
        active: () => active !== null,
    };
}
