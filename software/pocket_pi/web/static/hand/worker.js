// A classic worker lets MediaPipe load its local Emscripten script with importScripts.
let landmarker;

self.onmessage = async ({data}) => {
    try {
        if (data.type === "init") {
            const {FilesetResolver, HandLandmarker} = await import("./vendor/vision_bundle.mjs");
            const assets = new URL("./vendor/", self.location.href);
            const files = await FilesetResolver.forVisionTasks(new URL("wasm", assets).href);
            const options = data.options ?? {};
            const create = delegate => HandLandmarker.createFromOptions(files, {
                baseOptions: {modelAssetPath: new URL("hand_landmarker.task", assets).href, delegate},
                runningMode: "VIDEO",
                numHands: 1,
                minHandDetectionConfidence: options.minHandDetectionConfidence ?? .5,
                minHandPresenceConfidence: options.minHandPresenceConfidence ?? .5,
                minTrackingConfidence: options.minTrackingConfidence ?? .5,
            });
            let delegate = options.delegate === "GPU" ? "GPU" : "CPU", fallback = null;
            try {
                landmarker = await create(delegate);
            } catch (error) {
                // WebGL may be missing in the worker (or on the Pi); the CPU path always works.
                if (delegate !== "GPU") throw error;
                fallback = String(error?.message ?? error);
                delegate = "CPU";
                landmarker = await create(delegate);
            }
            self.postMessage({type: "ready", delegate, fallback});
        } else if (data.type === "frame") {
            const started = performance.now();
            const {landmarks} = landmarker.detectForVideo(data.frame, data.timestamp);
            self.postMessage({type: "result", landmarks: landmarks[0] ?? null, inferMs: performance.now() - started});
        }
    } catch (error) {
        self.postMessage({type: "error", message: String(error.message ?? error)});
    } finally {
        data.frame?.close();
    }
};
