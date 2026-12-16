const messageFor = {
    listening: "듣는 중…",
    transcribing: "음성을 글로 옮기는 중…",
    thinking: "생각 중…",
    speaking: "말하는 중…",
};
const historyError = "대화 기록을 불러오지 못했습니다.";

function publicMessage(value) {
    return typeof value === "string" && value.length <= 200 ? value.trim() : "";
}

export function mountChat(root, {getState, refresh, request, characterNames}) {
    const find = (id) => root.querySelector(`#${id}`);
    const form = find("chat-form"), input = find("chat-input"), history = find("chat-history");
    const turns = find("chat-turns"), empty = find("chat-empty"), status = find("chat-status");
    const mic = find("chat-mic"), cancel = find("chat-cancel"), send = find("chat-send");
    const announcement = find("chat-announcement");
    const drafts = new Map();
    let state = null;
    let messages = [];
    let active = null;
    let cancelling = false;
    let composing = false;
    let compositionEnded = -Infinity;
    let open = false;
    let follow = true;
    let notice = "";
    let error = false;
    let historyVersion = 0;
    let historyLoaded = false;

    function controls() {
        const busy = !state || !getState() || active || cancelling;
        mic.disabled = Boolean(busy);
        send.disabled = Boolean(busy || composing || !input.value.trim());
        cancel.disabled = !active || cancelling;
        const text = notice || (active && (messageFor[state.activity] || messageFor[active.startActivity])) || "";
        if (status.textContent !== text) status.textContent = text;
        status.dataset.error = String(error);
    }

    function scrollToLatest() {
        if (open && follow) history.scrollTop = history.scrollHeight;
    }

    function render() {
        const previousTop = history.scrollTop;
        const list = [...messages];
        const prompt = active?.preview?.transcript || active?.text;
        if (prompt) list.push({role: "user", content: prompt, pending: true});
        if (active?.preview?.reply) list.push({role: "assistant", content: active.preview.reply, pending: true});
        const character = characterNames[state?.character_id] || "캐릭터";
        const items = list.map(({role, content, pending}) => {
            const item = document.createElement("li");
            item.className = "chat-message";
            item.dataset.role = role;
            if (pending) item.dataset.pending = "";
            const author = document.createElement("span");
            author.className = "chat-message-author";
            author.textContent = role === "user" ? "나" : character;
            const body = document.createElement("p");
            body.className = "chat-message-body";
            body.textContent = content;
            item.append(author, body);
            return item;
        });
        turns.replaceChildren(...items);
        empty.hidden = items.length > 0;
        if (open && !follow) history.scrollTop = previousTop;
        scrollToLatest();
    }

    function displayVoicePreview() {
        const job = active, preview = state?.voice_preview;
        if (!job || job.mode !== "voice" || preview?.request_id !== job.request_id ||
            typeof preview.transcript !== "string" || !open || document.hidden) return;
        const hasReply = typeof preview.reply === "string" && Boolean(preview.reply.trim());
        if (!job.preview || (hasReply && !job.preview.reply)) {
            job.preview = preview;
            follow = true;
            render();
        }
        if (!hasReply || job.acknowledging) return;
        job.acknowledging = true;
        // Wait for a paint opportunity with the transcript and reply already in the DOM.
        requestAnimationFrame(() => requestAnimationFrame(async () => {
            if (active !== job || !open || document.hidden || cancelling) {
                job.acknowledging = false;
                return;
            }
            try {
                await request("/api/companion/displayed", {
                    request_id: job.request_id, generation: job.generation,
                }, {signal: AbortSignal.any([job.controller.signal, AbortSignal.timeout(2500)])});
            } catch { job.acknowledging = false; }
        }));
    }

    async function loadHistory() {
        if (!state || active || cancelling) return;
        const version = ++historyVersion;
        try {
            const incoming = (await request("/api/companion/history")).messages;
            if (version !== historyVersion || !Array.isArray(incoming)) return;
            messages = incoming.filter(({role, content}) =>
                (role === "user" || role === "assistant") && typeof content === "string");
            historyLoaded = true;
            if (notice === historyError) { notice = ""; error = false; controls(); }
            render();
        } catch {
            if (!open || version !== historyVersion || historyLoaded || notice) return;
            notice = historyError;
            error = true;
            controls();
        }
    }

    function restoreText(job) {
        if (job.draft && !input.value && state?.character_id === job.character) {
            input.value = job.draft;
            drafts.set(job.character, job.draft);
        }
    }

    async function submit(mode) {
        const current = getState();
        const draft = mode === "text" ? input.value : "";
        const text = draft.trim();
        if (!current || !state || active || cancelling || composing || (mode === "text" && !text)) return;
        if (text.length > 1024 && [...text].length > 1024) {
            notice = "메시지를 1,024자 이내로 입력해 주세요.";
            error = true;
            controls();
            return;
        }
        const job = {
            request_id: Array.from(crypto.getRandomValues(new Uint8Array(16)),
                (byte) => byte.toString(16).padStart(2, "0")).join(""),
            generation: current.generation,
            character: current.character_id, mode,
            startActivity: mode === "voice" ? "listening" : "thinking",
            controller: new AbortController(),
            draft,
            text,
        };
        active = job;
        historyVersion++;
        if (mode === "text") {
            input.value = "";
            drafts.delete(job.character);
        }
        notice = "";
        error = false;
        follow = true;
        controls();
        render();
        try {
            const payload = {request_id: job.request_id, generation: job.generation};
            const response = await request(`/api/companion/${mode}`, text ? {...payload, text} : {...payload, display_first: true},
                {signal: job.controller.signal});
            if (active !== job) return;
            if (response.request_id !== job.request_id || response.generation !== job.generation ||
                typeof response.reply !== "string" || !response.reply.trim()) throw new Error("Invalid reply");
            const said = text || response.transcript;
            if (typeof said === "string" && said.trim()) messages.push({role: "user", content: said});
            messages.push({role: "assistant", content: response.reply});
            job.completedReply = response.reply;
            if (mode === "voice" && response.warning) {
                notice = publicMessage(response.warning) || "답변을 표시했지만 음성 출력에 문제가 있습니다.";
            }
        } catch (reason) {
            if (active !== job) return;
            restoreText(job);
            notice = publicMessage(reason.publicMessage) || (reason.status === 503 && mode === "voice" ? "마이크를 사용할 수 없습니다." :
                reason.status === 409 ? "대화 요청을 완료하지 못했습니다. 다시 시도해 주세요." :
                    mode === "voice" ? "음성 대화에 실패했습니다." : "답변을 받지 못했습니다.");
            error = true;
        } finally {
            if (active === job) {
                active = null;
                controls();
                render();
                if (open && job.completedReply) announcement.textContent = job.completedReply;
                void refresh();
                if (!error) void loadHistory();
            }
        }
    }

    async function cancelActive(leaving = false) {
        const job = active;
        if (!job) return;
        active = null;
        cancelling = true;
        if (!leaving) notice = "취소 중…";
        error = false;
        controls();
        render();
        let completed = false;
        try {
            const result = await request("/api/companion/cancel", {request_id: job.request_id, generation: job.generation},
                {keepalive: leaving, signal: leaving ? undefined : AbortSignal.timeout(5000)});
            completed = result.cancelled === false;
            if (state?.generation === job.generation && !leaving) {
                notice = completed ? "이미 완료된 요청입니다." : "요청을 취소했습니다.";
            }
        } catch {
            if (state?.generation === job.generation && !leaving) {
                notice = "취소 응답을 확인하지 못했습니다.";
                error = true;
            }
        } finally {
            if (!completed) restoreText(job);
            job.controller.abort();
            cancelling = false;
            controls();
            if (!leaving) void refresh();
            if (open && (completed || !historyLoaded)) void loadHistory();
        }
    }

    input.addEventListener("input", () => {
        if (state) drafts.set(state.character_id, input.value);
        controls();
    });
    input.addEventListener("compositionstart", () => { composing = true; controls(); });
    input.addEventListener("compositionend", () => {
        composing = false;
        compositionEnded = performance.now();
        controls();
    });
    input.addEventListener("keyup", (event) => {
        event.stopPropagation();
        if (event.key === "Enter" && !composing) compositionEnded = -Infinity;
    });
    input.addEventListener("keydown", (event) => {
        event.stopPropagation();
        if (event.key !== "Enter" || composing || event.isComposing || event.keyCode === 229) return;
        if (performance.now() - compositionEnded < 120) {
            event.preventDefault();
            return;
        }
        if (event.shiftKey) return;
        event.preventDefault();
        if (!event.repeat) void submit("text");
    });
    form.addEventListener("submit", (event) => { event.preventDefault(); void submit("text"); });
    mic.addEventListener("click", () => void submit("voice"));
    cancel.addEventListener("click", () => void cancelActive());
    history.addEventListener("scroll", () => {
        if (open) follow = history.scrollHeight - history.scrollTop - history.clientHeight < 36;
    });

    return {
        update(next) {
            const changed = state?.session_id !== next?.session_id || state?.generation !== next?.generation;
            if (changed) {
                const sameSession = state?.session_id === next?.session_id;
                if (active) {
                    restoreText(active);
                    active.controller.abort();
                    active = null;
                }
                if (!sameSession) drafts.clear();
                composing = false;
                compositionEnded = -Infinity;
                historyVersion++;
                historyLoaded = false;
                messages = [];
                notice = "";
                error = false;
                announcement.textContent = "";
                follow = true;
                input.value = drafts.get(next?.character_id) || "";
            }
            state = next;
            displayVoicePreview();
            if (changed) {
                render();
                if (open) void loadHistory();
            }
            controls();
        },
        show(visible) {
            open = visible;
            if (visible) {
                displayVoicePreview();
                scrollToLatest();
                void loadHistory();
            } else {
                announcement.textContent = "";
            }
        },
        resize: scrollToLatest,
        leave() { void cancelActive(true); },
    };
}
