// A classic worker lets MediaPipe load its local Emscripten script with importScripts.
let landmarker;

self.onmessage = async ({data}) => {
    try {
        if (data.type === "init") {
            const {FilesetResolver, HandLandmarker} = await import("./vendor/vision_bundle.mjs");
            const assets = new URL("./vendor/", self.location.href);
            const files = await FilesetResolver.forVisionTasks(new URL("wasm", assets).href);
            landmarker = await HandLandmarker.createFromOptions(files, {
                baseOptions: {modelAssetPath: new URL("hand_landmarker.task", assets).href, delegate: "CPU"},
                runningMode: "VIDEO",
                numHands: 1,
            });
            self.postMessage({type: "ready", delegate: "CPU"});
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
