// Load and run the model only for an explicitly enabled hand camera.
export async function createHandDetector({signal} = {}) {
    signal?.throwIfAborted();
    const worker = new Worker(new URL("./worker.js", import.meta.url));
    let pending, closed = false, processing = false;
    // Telemetry for the last frame: worker send time and pure inference time.
    const timing = {send: NaN, infer: NaN, delegate: null};
    const aborted = () => new DOMException("손동작 카메라를 종료했어요.", "AbortError");

    function close(error = aborted()) {
        if (closed) return;
        closed = true;
        worker.terminate();
        signal?.removeEventListener("abort", cancel);
        pending?.reject(error);
        pending = null;
    }

    function cancel() { close(); }
    signal?.addEventListener("abort", cancel, {once: true});
    worker.onmessage = ({data}) => {
        if (data.type === "error") {
            close(new Error(data.message));
        } else {
            if (data.type === "ready") timing.delegate = data.delegate;
            timing.infer = data.inferMs;
            pending?.resolve(data.landmarks ?? null);
            pending = null;
        }
    };
    worker.onerror = event => close(new Error(event.message || "손 인식 모델을 실행할 수 없어요."));
    worker.onmessageerror = () => close(new Error("손 인식 결과를 읽을 수 없어요."));

    function request(message, transfer = []) {
        return new Promise((resolve, reject) => {
            pending = {resolve, reject};
            worker.postMessage(message, transfer);
        });
    }

    try {
        await request({type: "init"});
    } catch (error) {
        close();
        throw error;
    }
    return {
        close: cancel,
        timing,
        async detect(video, timestamp) {
            if (closed) throw aborted();
            if (processing) throw new Error("이전 손 인식이 진행 중이에요.");
            processing = true;
            let frame;
            try {
                frame = await createImageBitmap(video);
                if (closed) throw aborted();
                timing.send = performance.now();
                timing.infer = NaN;
                return await request({type: "frame", frame, timestamp}, [frame]);
            } finally {
                frame?.close();
                processing = false;
            }
        },
    };
}
