const protocol = "pocket-pi-desk-mate-exhibit";

export function mountDeskExhibit(element) {
    const document = element.ownerDocument;
    const host = document.defaultView;
    const listeners = new AbortController();
    const {signal} = listeners;
    const frame = document.createElement("iframe");
    let paused = false;
    let inView = true;
    frame.title = "Desk Mate 전시";
    frame.setAttribute("sandbox", "allow-scripts allow-same-origin");
    Object.assign(frame.style, {
        display: "block", border: "0", width: "100%", height: "clamp(320px, 55vh, 560px)",
        borderRadius: "12px",
    });

    function sync() {
        frame.contentWindow?.postMessage({
            protocol,
            active: !paused && inView && !document.hidden && frame.getClientRects().length > 0,
        }, host.location.origin);
    }

    function destroy() {
        if (signal.aborted) return;
        paused = true;
        sync();
        listeners.abort();
        observer?.disconnect();
        frame.remove();
    }

    const observer = host.IntersectionObserver ? new host.IntersectionObserver(entries => {
        inView = entries.at(-1).isIntersecting;
        sync();
    }) : null;
    frame.addEventListener("load", sync, {signal});
    document.addEventListener("visibilitychange", sync, {signal});
    host.addEventListener("pagehide", destroy, {signal});
    frame.src = new URL("../../desk-mate-exhibit/index.html", import.meta.url);
    element.append(frame);
    observer?.observe(frame);

    return {pause(value) { paused = Boolean(value); sync(); }, destroy};
}
