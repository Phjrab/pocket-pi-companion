// Retry only while a camera feature is enabled. Permission denial goes straight to the UI.
export async function openWebcam(media, constraints, signal, waiting) {
    for (;;) {
        signal.throwIfAborted();
        try {
            return await media.getUserMedia(constraints);
        } catch (error) {
            signal.throwIfAborted();
            if (!["NotFoundError", "NotReadableError", "AbortError"].includes(error.name)) throw error;
        }
        waiting();
        await new Promise(resolve => {
            const wake = () => {
                clearTimeout(timer);
                media.removeEventListener?.("devicechange", wake);
                signal.removeEventListener("abort", wake);
                resolve();
            };
            const timer = setTimeout(wake, 2000);
            media.addEventListener?.("devicechange", wake);
            signal.addEventListener("abort", wake, {once: true});
        });
    }
}
