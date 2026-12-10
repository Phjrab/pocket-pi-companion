const {spawn} = require("node:child_process");
const {once} = require("node:events");
const {createInterface} = require("node:readline");
const path = require("node:path");

const fixture = String.raw`
from werkzeug.serving import WSGIRequestHandler, make_server
from pocket_pi.web.application import create_app

class Quiet(WSGIRequestHandler):
    def log_request(self, *args, **kwargs):
        pass

app = create_app(dict(DEVICE_MODE='none', CAMERA_DEVICE=None, STUDY_API_KEY=None,
                      STUDY_MODEL=None, POCKET_PROFILE=None, POCKET_SETTINGS=None))
server = make_server('127.0.0.1', 0, app, threaded=True, request_handler=Quiet)
try:
    print(server.server_port, flush=True)
    server.serve_forever()
finally:
    app.extensions['desk'].close()
`;

async function withHandServer(run) {
    const originals = process.env.POCKET_ORIGINALS_ROOT;
    const checkout = process.env.POCKET_TEST_SOURCE || path.resolve(__dirname, "../../..");
    const server = spawn(process.env.PYTHON || "python", ["-u", "-c", fixture], {
        cwd: path.join(checkout, "software"),
        env: {...process.env, POCKET_ORIGINALS_ROOT: originals ? path.resolve(originals) : "", PYTHONDONTWRITEBYTECODE: "1"},
        stdio: ["ignore", "pipe", "inherit"],
    });
    const stdout = createInterface({input: server.stdout});
    const deadline = AbortSignal.timeout(15_000);
    try {
        const port = await Promise.race([
            once(stdout, "line", {signal: deadline}).then(([line]) => line),
            once(server, "exit", {signal: deadline}).then(([code]) => { throw new Error(`Hand fixture exited (${code})`); }),
        ]);
        if (!/^\d+$/.test(port)) throw new Error(`Hand fixture reported an invalid port: ${port}`);
        return await run(`http://127.0.0.1:${port}`);
    } finally {
        stdout.close();
        if (server.pid && server.exitCode === null && server.signalCode === null) {
            const stopped = once(server, "exit", {signal: AbortSignal.timeout(5_000)});
            server.kill();
            await stopped;
        }
    }
}

module.exports = {withHandServer};
