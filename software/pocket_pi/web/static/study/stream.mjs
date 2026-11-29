const MAX_BUFFER = 200_000;

export async function readStudyStream(response, requestId, onDelta) {
    if (!response.ok) {
        const data = await response.json().catch(() => ({}));
        throw new Error(data.error || "풀이 요청을 접수하지 못했어요.");
    }
    if (!response.body || !response.headers.get("Content-Type")?.startsWith("application/x-ndjson")) {
        throw new Error("풀이 응답 형식을 확인할 수 없어요.");
    }
    const reader = response.body.getReader();
    const decoder = new TextDecoder("utf-8", { fatal: true });
    const incomplete = () => new Error("풀이가 끝나기 전에 응답이 끊겼어요. 다시 요청할 수 있어요.");
    let buffer = "";
    let answer = "";
    let problemId = null;
    try {
        for (;;) {
            const { done, value } = await reader.read();
            if (done) throw incomplete();
            buffer += decoder.decode(value, { stream: true });
            let end;
            while ((end = buffer.indexOf("\n")) !== -1) {
                if (end > MAX_BUFFER) throw incomplete();
                const raw = buffer.slice(0, end);
                buffer = buffer.slice(end + 1);
                let row;
                try {
                    row = JSON.parse(raw);
                } catch {
                    throw incomplete();
                }
                if (row?.request_id !== requestId || typeof row.problem_id !== "string") throw incomplete();
                if (problemId === null) {
                    if (!row.problem_id || row.done || row.delta || row.error) throw incomplete();
                    problemId = row.problem_id;
                    continue;
                }
                if (row.problem_id !== problemId) throw incomplete();
                if (typeof row.error === "string") throw new Error(row.error);
                if (row.done === true) {
                    if (!answer.trim() || row.answer !== answer.trim()) throw incomplete();
                    return { answer: row.answer, problemId };
                }
                if (typeof row.delta !== "string") throw incomplete();
                answer += row.delta;
                if (answer.length > MAX_BUFFER) throw incomplete();
                onDelta(answer);
            }
            if (buffer.length > MAX_BUFFER) throw incomplete();
        }
    } finally {
        void reader.cancel().catch(() => {});
        reader.releaseLock();
    }
}
