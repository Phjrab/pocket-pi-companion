import { createStudyCamera, imageFile } from "./camera.mjs";
import { showStudyMath } from "./math.mjs";
import { readStudyStream } from "./stream.mjs";

const MAX_IMAGE_BYTES = 3 * 1024 * 1024;
const IMAGE_TYPES = new Set(["image/jpeg", "image/png", "image/webp"]);
const DISCONNECTED = "공부 도구에 연결할 수 없어요.";
const EXAMPLE_SOLUTION = [
    "문제  $2x + 6 = 14$를 풀어 보세요.",
    "",
    "1. 양변에서 6을 빼면 $2x = 8$입니다.",
    "2. 양변을 2로 나누면 $x = 4$입니다.",
    "",
    "답  $x = 4$",
].join("\n");

function requestId() {
    return [...crypto.getRandomValues(new Uint8Array(16))].map(value =>
        value.toString(16).padStart(2, "0")).join("");
}

function send(path, data, options) {
    return fetch("/api/study/" + path, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(data),
        ...options,
    });
}

async function post(path, data, options) {
    const response = await send(path, data, options);
    const payload = await response.json().catch(() => ({}));
    if (!response.ok) throw new Error(payload.error || DISCONNECTED);
    return payload;
}

export function mountStudy(element, context) {
    const root = document.createElement("div");
    root.className = "study-tool";
    root.hidden = true;
    root.innerHTML = /* html */ `
        <p data-study='setup' class='study-status' role='status'>풀이 설정 확인 중</p>
        <button class='desk-button study-start' type='button' data-study='settings' aria-expanded='false' hidden>풀이 설정</button>
        <fieldset data-study='models' hidden><legend>풀이 모델</legend><div class='study-actions'></div></fieldset>
        <button class='desk-button study-start' type='button' data-study='example'
            aria-expanded='false'>예시 풀이 보기</button>
        <section data-study='examplePanel' class='study-example' aria-label='예시 문제 풀이' hidden>
            <h3>예시 문제 풀이</h3>
            <div data-study='exampleAnswer' class='study-answer'></div>
        </section>
        <div data-study='prepare'>
            <div class='study-camera-controls'>
                <label>카메라
                    <select class='desk-button' data-study='source'>
                        <option value='browser'>이 기기의 웹캠</option>
                        <option value='server' disabled>Pi 서버 카메라</option>
                        <option value='hand' hidden>손동작 웹캠</option>
                    </select>
                </label>
                <button class='desk-button' type='button' data-study='camera'>카메라 켜기</button>
            </div>
            <p data-study='cameraStatus' class='study-status' role='status'>카메라 꺼짐</p>
            <video data-study='video' muted playsinline hidden aria-label='이 기기의 웹캠 미리보기'></video>
            <img data-study='serverImage' hidden alt='Pi 서버 카메라 미리보기'>
            <div class='study-actions'>
                <label class='study-check'><input type='checkbox' data-study='auto'> 자동 촬영</label>
                <button class='desk-button desk-primary' type='button' data-study='snap' disabled>지금 촬영</button>
                <label class='desk-button study-file'>문제 사진 선택
                    <input type='file' data-study='file' accept='image/jpeg,image/png,image/webp'>
                </label>
            </div>
        </div>
        <img data-study='photo' alt='선택한 문제 사진' hidden>
        <div data-study='photoActions' class='study-actions' hidden>
            <button class='desk-button' type='button' data-study='remove'>사진 지우기</button>
            <button class='desk-button' type='button' data-study='ocr' disabled>사진 글자 읽기 (선택)</button>
            <span data-study='ocrHint' class='study-status'></span>
        </div>
        <form data-study='problemForm'>
            <label>문제 내용
                <textarea data-study='problemText' rows='3' maxlength='3000'
                    placeholder='문제를 적거나 사진을 추가하세요'></textarea>
            </label>
            <button class='desk-button desk-primary study-start' type='submit' data-study='solve' disabled>풀이 요청</button>
        </form>
        <p data-study='status' class='study-status' role='status'></p>
        <button class='desk-button study-start' type='button' data-study='cancel' hidden>풀이 취소</button>
        <p data-study='partial' class='study-answer' hidden></p>
        <section data-study='answers' aria-label='문제 풀이와 후속 답변' hidden></section>
        <form data-study='followForm' hidden>
            <label>이 문제에 추가 질문
                <textarea data-study='followText' rows='2' maxlength='3000' placeholder='예: 두 번째 줄에서 왜 6을 빼나요?'></textarea>
            </label>
            <div class='study-actions'>
                <button class='desk-button desk-primary' type='submit' data-study='follow' disabled>추가 질문 보내기</button>
                <button class='desk-button' type='button' data-study='reset'>새 문제</button>
            </div>
        </form>
    `;
    const stylesheet = document.createElement("link");
    stylesheet.rel = "stylesheet";
    stylesheet.href = new URL("./study.css", import.meta.url);
    element.replaceChildren(stylesheet, root);

    const ui = Object.fromEntries([...root.querySelectorAll("[data-study]")].map(node => [node.dataset.study, node]));
    ui.examplePanel.id = "study-example-" + requestId();
    ui.example.setAttribute("aria-controls", ui.examplePanel.id);
    ui.models.id = "study-models-" + requestId();
    ui.settings.setAttribute("aria-controls", ui.models.id);
    const preferenceKey = "pocket-pi.study.model";
    let selectedModel = "";
    function chooseModel(model) {
        selectedModel = model;
        for (const button of ui.models.querySelectorAll("button")) {
            button.setAttribute("aria-pressed", String(button.value === model));
            button.classList.toggle("desk-primary", button.value === model);
        }
        const label = ui.models.querySelector('[aria-pressed="true"]')?.textContent;
        ui.settings.textContent = label ? "풀이 설정 · " + label : "풀이 설정";
    }
    function loadModels(status) {
        const names = status.models || [];
        const choices = ui.models.querySelector(".study-actions");
        choices.replaceChildren();
        ui.settings.hidden = !names.length;
        ui.models.hidden = !names.length || ui.settings.getAttribute("aria-expanded") !== "true";
        const labels = {"gpt-6.2-sol": "GPT-6.2 Sol", "gpt-6.2-astra": "GPT-6.2 Astra"};
        for (const name of names) {
            const button = document.createElement("button");
            button.type = "button";
            button.className = "desk-button";
            button.value = name;
            button.textContent = labels[name] || name;
            button.addEventListener("click", () => {
                chooseModel(name);
                try { localStorage.setItem(preferenceKey, name); } catch { /* In-memory choice still applies. */ }
            });
            choices.append(button);
        }
        let saved = selectedModel;
        try { saved = localStorage.getItem(preferenceKey) || saved; } catch { /* Storage may be disabled. */ }
        chooseModel(names.includes(saved) ? saved : status.default_model || "");
    }
    ui.settings.addEventListener("click", () => {
        ui.models.hidden = !ui.models.hidden;
        ui.settings.setAttribute("aria-expanded", String(!ui.models.hidden));
    });
    let choseSource = false;
    let cameraStatusTimer, lastCameraStatus;
    ui.source.addEventListener("change", () => { choseSource = true; });
    function showCamera(status) {
        lastCameraStatus = status;
        const server = ui.source.querySelector("[value=server]");
        const shared = ui.source.querySelector("[value=hand]");
        shared.hidden = shared.disabled = !context.handStream?.() && !(camera.active() && ui.source.value === "hand");
        server.disabled = !status.camera_auto && status.camera !== "ready";
        if (status.camera_auto) {
            server.textContent = status.camera === "ready" ? "Pi 웹캠 · 연결됨" : "Pi 웹캠 · 연결 대기";
        }
        if (!camera.active() && (!choseSource || ui.source.selectedOptions[0]?.disabled)) {
            ui.source.value = !shared.disabled ? "hand" : status.camera_auto ? "server" : "browser";
        }
    }
    async function watchCamera(controller) {
        if (opening !== controller) return;
        try {
            const response = await fetch("/api/study/status", {
                cache: "no-store", signal: AbortSignal.any([controller.signal, AbortSignal.timeout(3500)]),
            });
            if (response.ok) {
                const status = await response.json();
                if (opening === controller) showCamera(status);
            }
        } catch { /* Retry while the study panel is open. */ }
        if (opening === controller) cameraStatusTimer = setTimeout(() => watchCamera(controller), 3000);
    }
    let opened = false;
    let destroyed = false;
    let ready = false;
    let canOCR = false;
    let opening;
    let generationTimer;
    let scope;
    let photo = null;
    let photoUrl;
    let photoVersion = 0;
    let problemId = null;
    let active = null;
    let reading = null;
    let canCapture = false;

    function sameScope(first, second) {
        return Boolean(first && second && first.generation === second.generation && first.session_id === second.session_id);
    }

    function current(target) {
        return opened && sameScope(target, context.getState());
    }

    function syncControls() {
        ui.prepare.hidden = ui.problemForm.hidden = Boolean(problemId);
        ui.followForm.hidden = !problemId;
        ui.models.disabled = Boolean(active);
        ui.cancel.hidden = !active;
        ui.solve.disabled = !scope || !ready || Boolean(active) || !(photo || ui.problemText.value.trim());
        ui.follow.disabled = !ready || Boolean(active) || !ui.followText.value.trim();
        ui.file.disabled = ui.problemText.disabled = ui.followText.disabled = Boolean(active);
        ui.photoActions.hidden = !photo || Boolean(problemId);
        ui.remove.disabled = Boolean(active);
        ui.ocr.disabled = !canOCR || !photo || Boolean(active || reading);
        ui.camera.disabled = !scope || Boolean(active);
        ui.auto.disabled = Boolean(active);
        ui.snap.disabled = !canCapture || Boolean(active);
    }

    function clearPreview() {
        ++photoVersion;
        reading?.abort();
        reading = null;
        if (photoUrl) URL.revokeObjectURL(photoUrl);
        photoUrl = null;
        photo = null;
        ui.photo.removeAttribute("src");
        ui.photo.hidden = true;
        ui.file.value = "";
        syncControls();
    }

    async function preview(blob) {
        if (!opened || active || !current(scope)) return;
        if (!IMAGE_TYPES.has(blob.type) || !blob.size || blob.size > MAX_IMAGE_BYTES) {
            ui.status.textContent = "3MB 이하인 JPEG, PNG 또는 WebP 사진을 선택해 주세요.";
            return;
        }
        const version = ++photoVersion;
        const url = URL.createObjectURL(blob);
        const decoded = new Image();
        try {
            decoded.src = url;
            await decoded.decode();
            if (version !== photoVersion || !current(scope)) return;
            if (decoded.naturalWidth * decoded.naturalHeight > 12_000_000) {
                throw new Error("1,200만 픽셀 이하인 사진을 선택해 주세요.");
            }
            reading?.abort();
            reading = null;
            if (photoUrl) URL.revokeObjectURL(photoUrl);
            photoUrl = url;
            photo = blob;
            ui.photo.src = url;
            ui.photo.hidden = false;
            ui.status.textContent = ready ? "사진을 확인한 뒤 풀이 요청을 누르세요." : "사진이 준비됐어요. 서버 풀이 설정을 확인해 주세요.";
            syncControls();
        } catch (error) {
            if (version === photoVersion && current(scope)) {
                ui.status.textContent = error.message.includes("픽셀") ? error.message : "사진을 열 수 없어요.";
            }
        } finally {
            if (photoUrl !== url) URL.revokeObjectURL(url);
        }
    }

    const camera = createStudyCamera({
        video: ui.video, image: ui.serverImage, status: ui.cameraStatus, onCapture: preview, current, post, handStream: context.handStream,
        onChange(running, available) {
            context.onStudyCamera?.(running && ui.source.value !== "hand");
            canCapture = available;
            ui.camera.textContent = running ? "카메라 끄기" : "카메라 켜기";
            ui.source.disabled = running;
            syncControls();
        },
    });

    function notifyCancel(job) {
        void post("cancel", { generation: job.scope.generation, request_id: job.id }, { keepalive: true })
            .catch(() => {});
    }

    function cancel(message = "") {
        const job = active;
        active = null;
        if (job) {
            job.abort.abort();
            notifyCancel(job);
        }
        ui.partial.hidden = true;
        ui.partial.textContent = "";
        ui.status.textContent = message;
        syncControls();
    }

    function resetLocal() {
        problemId = null;
        ui.problemText.value = ui.followText.value = "";
        ui.answers.replaceChildren();
        ui.answers.hidden = true;
        clearPreview();
    }

    function checkScope() {
        const next = context.getState();
        if (scope === next || sameScope(scope, next)) return;
        if (!scope) {
            scope = next;
            syncControls();
            return;
        }
        cancel("캐릭터가 바뀌었어요. 새 문제를 입력해 주세요.");
        camera.stop();
        resetLocal();
        scope = next;
        syncControls();
    }

    function addAnswer(answer, question) {
        const entry = document.createElement("article");
        if (question) {
            const prompt = document.createElement("p");
            prompt.className = "study-question";
            prompt.textContent = question;
            entry.append(prompt);
        }
        const result = document.createElement("div");
        result.className = "study-answer";
        entry.append(result);
        ui.answers.append(entry);
        ui.answers.hidden = false;
        showStudyMath(result, answer);
    }

    async function submit(follow) {
        checkScope();
        if (!opened || !ready || active || !scope || (follow && !problemId)) return;
        const text = (follow ? ui.followText : ui.problemText).value.trim();
        const selectedPhoto = follow ? null : photo;
        if (!text && !selectedPhoto) return;
        const job = { id: requestId(), scope, abort: new AbortController() };
        active = job;
        camera.stop();
        reading?.abort();
        reading = null;
        // Ignore an image decode started before the submit button was pressed.
        ++photoVersion;
        ui.status.textContent = "풀이 API 응답을 기다리는 중…";
        syncControls();
        const owns = () => active === job && current(job.scope);
        const deadline = AbortSignal.timeout(125_000);
        let lastUpdate = -Infinity;
        try {
            const body = { generation: job.scope.generation, request_id: job.id, text };
            if (selectedModel) body.model = selectedModel;
            if (follow) body.problem_id = problemId;
            if (selectedPhoto) body.image = await imageFile(selectedPhoto);
            if (!owns()) return;
            const response = await send(follow ? "follow-up" : "solve", body, {
                signal: AbortSignal.any([job.abort.signal, deadline]),
            });
            const result = await readStudyStream(response, job.id, answer => {
                const now = performance.now();
                if (!owns() || now - lastUpdate < 110) return;
                lastUpdate = now;
                ui.status.textContent = "풀이를 받는 중…";
                ui.partial.textContent = answer;
                ui.partial.hidden = false;
            });
            if (!owns()) return;
            await context.refresh();
            if (!owns()) return;
            problemId = result.problemId;
            addAnswer(result.answer, follow ? text : "");
            if (follow) ui.followText.value = "";
            ui.status.textContent = "답변 아래에서 같은 문제에 추가 질문을 할 수 있어요.";
        } catch (error) {
            if (owns()) {
                if (deadline.aborted) {
                    notifyCancel(job);
                    ui.status.textContent = "풀이 응답 시간이 초과됐어요. 다시 요청할 수 있어요.";
                } else {
                    ui.status.textContent = error instanceof TypeError ? DISCONNECTED : error.message;
                }
            }
        } finally {
            if (active === job) {
                active = null;
                ui.partial.hidden = true;
                ui.partial.textContent = "";
                syncControls();
            }
        }
    }

    ui.example.addEventListener("click", () => {
        const show = ui.examplePanel.hidden;
        ui.examplePanel.hidden = !show;
        ui.example.setAttribute("aria-expanded", String(show));
        ui.example.textContent = show ? "예시 풀이 접기" : "예시 풀이 보기";
        if (show && !ui.exampleAnswer.hasChildNodes()) {
            showStudyMath(ui.exampleAnswer, EXAMPLE_SOLUTION);
        }
    });
    ui.problemForm.addEventListener("submit", event => { event.preventDefault(); void submit(false); });
    ui.followForm.addEventListener("submit", event => { event.preventDefault(); void submit(true); });
    ui.problemText.addEventListener("input", syncControls);
    ui.followText.addEventListener("input", syncControls);
    ui.cancel.addEventListener("click", () => cancel("요청을 취소했어요."));
    ui.reset.addEventListener("click", () => {
        if (!current(scope)) { checkScope(); return; }
        const previous = problemId;
        cancel();
        resetLocal();
        if (previous) {
            void post("reset", { generation: scope.generation, problem_id: previous }, { keepalive: true }).catch(() => {});
        }
        ui.problemText.focus();
    });
    ui.file.addEventListener("change", () => {
        const file = ui.file.files[0];
        if (file) {
            if (camera.active()) camera.stop();
            void preview(file);
        }
        ui.file.value = "";
    });
    ui.remove.addEventListener("click", () => { clearPreview(); ui.status.textContent = ""; });
    ui.camera.addEventListener("click", () => {
        checkScope();
        if (camera.active()) camera.stop();
        else if (scope) {
            showCamera(lastCameraStatus ?? {});
            void camera.start(ui.source.value, scope, requestId());
        }
    });
    ui.auto.addEventListener("change", () => camera.auto(ui.auto.checked));
    ui.snap.addEventListener("click", () => { void camera.capture(); });
    ui.ocr.addEventListener("click", async () => {
        if (!photo || reading || !current(scope)) return;
        const version = photoVersion;
        const existingText = ui.problemText.value;
        const target = scope;
        const read = new AbortController();
        reading = read;
        syncControls();
        ui.status.textContent = "사진 글자를 읽는 중…";
        try {
            const image = await imageFile(photo);
            if (read.signal.aborted) return;
            const result = await post("ocr", { generation: target.generation, image }, { signal: read.signal });
            if (reading !== read || version !== photoVersion || !current(target)) return;
            if (!result.text) {
                ui.status.textContent = "읽을 수 있는 글자가 없어요. 문제를 직접 입력할 수 있어요.";
                return;
            }
            if (ui.problemText.value === existingText) {
                ui.problemText.value = [existingText, result.text].filter(Boolean).join("\n").slice(0, 3000);
                ui.status.textContent = "인식한 글자를 확인한 다음 풀이 요청을 눌러 주세요.";
            } else ui.status.textContent = "입력 중인 글을 유지했어요. 글자 읽기를 다시 실행할 수 있어요.";
        } catch (error) {
            if (reading === read && current(target)) ui.status.textContent = error.message;
        } finally {
            if (reading === read) reading = null;
            syncControls();
        }
    });

    async function open() {
        if (opened || destroyed) return;
        opened = true;
        root.hidden = false;
        if (scope) checkScope();
        else scope = context.getState();
        generationTimer = setInterval(checkScope, 250);
        const controller = new AbortController();
        opening = controller;
        try {
            const response = await fetch("/api/study/status", {
                cache: "no-store", signal: AbortSignal.any([controller.signal, AbortSignal.timeout(4500)]),
            });
            if (!response.ok) throw new Error(DISCONNECTED);
            const status = await response.json();
            if (opening !== controller) return;
            loadModels(status);
            ready = status.ready === true;
            canOCR = status.ocr === true;
            showCamera(status);
            if (status.camera_auto) cameraStatusTimer = setTimeout(() => watchCamera(controller), 3000);
            ui.ocrHint.textContent = canOCR ? "" : ready
                ? "이 기기에서는 글자 추출을 사용할 수 없어요. 사진 그대로 풀이를 요청하세요."
                : "이 기기에서는 사진의 글자 추출을 사용할 수 없어요.";
            ui.setup.textContent = ready ? "풀이와 후속 질문은 외부 API로 전송됩니다." : status.error || DISCONNECTED;
        } catch {
            if (opening !== controller) return;
            ready = canOCR = false;
            ui.setup.textContent = DISCONNECTED;
        } finally {
            if (opening === controller) syncControls();
        }
    }

    function close() {
        opened = false;
        root.hidden = true;
        clearInterval(generationTimer);
        clearTimeout(cameraStatusTimer);
        opening?.abort();
        opening = null;
        reading?.abort();
        reading = null;
        camera.stop();
        cancel();
    }

    function stopHiddenCamera() {
        if (document.hidden && camera.active()) camera.stop();
    }

    document.addEventListener("visibilitychange", stopHiddenCamera);
    window.addEventListener("pagehide", close);
    return {
        open, close,
        destroy() {
            close();
            destroyed = true;
            document.removeEventListener("visibilitychange", stopHiddenCamera);
            window.removeEventListener("pagehide", close);
            clearPreview();
            element.replaceChildren();
        },
    };
}
