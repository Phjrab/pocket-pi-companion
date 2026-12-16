const poses = ["fist", "palm", "scissors"];
const labels = {fist: "바위", palm: "보", scissors: "가위"};

export function rpsResult(user, character) {
    const player = poses.indexOf(user), opponent = poses.indexOf(character);
    if (player < 0 || opponent < 0) return "retry";
    return ["draw", "win", "loss"][(player - opponent + 3) % 3];
}

export function createRpsGame(host, config, {describe, tick, result, ready, ended, random = Math.random}) {
    const score = {user: 0, character: 0, draws: 0};
    let round, timer;

    function cancel() {
        host.clearTimeout(timer);
        round = null;
    }

    function advance() {
        if (!round || !ready()) { cancel(); return; }
        const now = host.performance.now();
        const count = Math.ceil((round.deadline - now) / config.rpsBeatMs);
        if (count > 0) {
            if (round.count !== count) {
                round.count = count;
                describe(`가위바위보 · ${count}`);
                tick(count);
            }
            timer = host.setTimeout(advance, Math.max(0, round.deadline - (count - 1) * config.rpsBeatMs - now));
            return;
        }
        const {pose, at, deadline} = round;
        cancel();
        ended?.();
        const user = at <= deadline && deadline - at <= config.rpsSampleMs ? pose : null;
        const character = poses[Math.floor(random() * poses.length)];
        const outcome = rpsResult(user, character);
        if (outcome === "retry") {
            describe("손 모양을 읽지 못했어요. 가위바위보를 눌러 다시 해요.");
            return;
        }
        if (outcome === "win") score.user++;
        else if (outcome === "loss") score.character++;
        else score.draws++;
        const verdict = {win: "이겼어요!", loss: "캐릭터가 이겼어요!", draw: "비겼어요!"}[outcome];
        describe(`나 ${labels[user]} · 캐릭터 ${labels[character]} · ${verdict} ${score.user} : ${score.character}`);
        result(outcome, {...score});
    }

    return {
        start() {
            if (round || !ready()) return false;
            round = {deadline: host.performance.now() + config.rpsBeatMs * 3, count: 0, at: -Infinity};
            advance();
            return true;
        },
        cancel,
        sample(pose, at) {
            if (round && at >= round.at && at <= round.deadline) Object.assign(round, {pose, at});
        },
        get active() { return Boolean(round); },
    };
}
