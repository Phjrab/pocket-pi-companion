# Local text chat launcher

Run from `software/` in the Pi's existing local graphical session. The launcher
uses an existing executable, local GGUF model, original artwork, and the app's
normal settings file. Supply the verified
[offline original ASCII directory](../README.md#offline-original-ascii-installation)
and the optional private 3D directory for those display modes. Use the
corresponding flags in the launcher or desktop installer.

```sh
.venv/bin/python scripts/run_local_chat.py \
  --server /path/to/llama-server \
  --model /path/to/Qwen3-1.7B-Q4_K_M.gguf \
  --config config/hdmi-local-chat.json \
  --assets assets/private_characters \
  --settings ~/.config/pocket-pi/settings.json \
  --original-ascii-assets "$ORIGINAL_ASCII" --three-d-assets "$ASSETS_3D" \
  --fullscreen
```

Supply the existing app settings path to preserve the user's current choices.
The app may save choices to that file in the normal way. Paths are explicit;
the launcher does not assume a device checkout location. Windowed use can omit
`--fullscreen` and set `--window-size 1280x800`.

Before starting the server, the launcher requires existing local files and an
asset directory, plus this configuration contract:

```json
{
  "peripherals": {},
  "voice": {"enabled": false},
  "text_chat": {
    "enabled": true,
    "endpoint": "http://127.0.0.1:18080/v1/chat/completions",
    "model": "local",
    "timeout": 90,
    "max_tokens": 96
  }
}
```

Other text-chat settings belong to the app's configuration schema. This mode
has no microphone, speech synthesis or GPIO access. Text entry requires the
app's supported keyboard/input method; a touchscreen alone does not establish
that text entry works.

The server listens only on 127.0.0.1:18080 with alias `local`, CPU-only,
3 generation threads, 3 batch threads, context 2048 and one slot. It uses
`--jinja --chat-template-kwargs '{"enable_thinking":false}' --no-webui`, the
nonthinking flags reported working with the device's llama.cpp b12375 build.
`--reasoning off` support has not been established and is not assumed.
The executable's arguments must be compatible with that build.

A busy port is an error. The launcher neither adopts nor kills an existing
listener. Close its owner deliberately before retrying. After spawn, readiness
checks poll the owned process and `/health` for up to 120 seconds. Loading
failure stops the attempt before opening the app. If a second process races
for the port after the availability probe, server bind failure is expected to
be caught by the process/readiness checks.

The app runs in the same Python process. Its normal exit, a startup failure,
Ctrl+C, or SIGTERM triggers cleanup of the launcher-owned server: TERM, a
5-second wait, then KILL and another bounded wait if necessary. Repeated
interrupt signals are ignored once shutdown begins. Forced termination of the
launcher itself (for example SIGKILL or power loss) cannot run Python cleanup.

Server stdout/stderr are discarded, and the launcher does not write prompts,
replies or a conversation log. Console messages report lifecycle state only;
exception payloads from runtime failures are not printed because they may
contain conversation text. This differs from the fixed-prompt benchmark
`check_local_llm.py`, which intentionally writes its fixed test response and
server log. App-level conversation handling follows the app implementation.

Mock lifecycle tests (no live server, model, network, or GUI):

```sh
python -m unittest discover -s tests -p test_local_chat_launcher.py -v
```

See the dated validation report for current local and Pi test counts. Unit
tests use mocked processes and connections; they do not contact OpenAI.

## Provider selection and API-key registration

Open **설정 열기 → AI 설정** (use **다음 설정** to reach it), select **로컬 AI**
or **OpenAI**, and save. OpenAI's default model is `gpt-6.1-terra`, as requested
by the user; the model field is editable. The exact Terra model sends
`reasoning: {"effort": "none"}` for short companion replies. Other model names
do not receive that model-specific setting. A missing key, connection error,
account limit or inaccessible model is reported without falling back to a
different provider. No API call occurs merely on saving or starting the app.

The integration uses the official [Responses API](https://developers.openai.com/api/reference/resources/responses/methods/create)
and [GPT-6.1 Terra model ID](https://developers.openai.com/api/docs/models/gpt-6.1-terra).
Requests go only to `https://api.openai.com/v1/responses`, with verified TLS,
no proxy or redirect following, `store: false`, a 20-second deadline, and a
512-token output cap. `store: false` is not a promise of zero provider-side
retention under all service policies.

Register an OpenAI API key through the masked settings field. A blank field
keeps the existing key; **키 삭제** removes it. The key is stored separately in
`~/.config/pocket-pi/chat-private/openai-key.json` (0600, private directory 0700),
with nonsecret provider/model selection in `provider.json`. This is an
access-restricted file, not an encrypted keychain. The location is independent
of `--settings`, outside the project. Never put a real key in this repository,
command-line arguments, launcher logs, screenshots, or test fixtures.
External transmission and API charges apply only after
the user explicitly selects OpenAI and sends a message. A local llama-server
started by this launcher may remain running while OpenAI is selected; provider
selection does not change this launcher's ownership or shutdown rules.

Messages and replies remain in memory (up to four turns for each character),
not conversation files. Switching providers clears every character's history
and cancels any pending reply, so local history is not silently sent to OpenAI.
Changing characters, cancelling, clearing memory or closing the app also
rejects late responses. **대화** opens the right-hand panel. **접기** preserves
the draft and the active request. **취소** cancels the request. Enter sends
after composition ends, and Shift+Enter inserts a line. **키보드** shows
Squeekboard through the session bus. The app can start the installed keyboard
on an explicit show request when the desktop service is unavailable.

With an enabled voice profile, locally transcribed speech uses the same
selected provider, character history and device-fact checks as typed text.
Selecting OpenAI can therefore send the transcript and recent conversation
to that provider. The stock local-chat profile keeps voice disabled. With a configured voice profile, the panel’s 마이크 button starts one recording. If playback fails after synthesis, the recognized question and reply remain in the panel.


## Desktop shortcut

Install from the intended checkout, using its venv Python. All executable,
model, configuration and asset paths must already exist:

```sh
.venv/bin/python scripts/install_desktop_entry.py \
  --python "$PWD/.venv/bin/python" \
  --server /path/to/llama-server \
  --model /path/to/Qwen3-1.7B-Q4_K_M.gguf \
  --config config/hdmi-local-chat.json \
  --assets assets/private_characters \
  --settings ~/.config/pocket-pi/settings.json \
  --original-ascii-assets "$ORIGINAL_ASCII" --three-d-assets "$ASSETS_3D"
```

The installer writes `pocket-pi-local-chat.desktop` in the user's applications
directory and the desktop returned by `xdg-user-dir DESKTOP`, plus an SVG icon
in the user's data icons directory. Paths outside the home directory, symlink
destinations and unrelated existing files are refused. Its own marked entries
can be regenerated. Desktop entries are executable (0755), use absolute quoted
Exec arguments and working directory, `Terminal=false`, and no shell. The
installer does not grant desktop-manager trust metadata; a desktop may ask the
user to allow launching the shortcut on first use. No sudo or autostart is used.
Remove those two entries and the generated icon to uninstall the shortcuts.

The shortcut shows a loading window while the local model starts; Cancel stops
the attempt and cleans up its owned server. Startup errors use a touch-friendly
notification that closes automatically after 30 seconds. Without a usable GUI,
the same message goes to stderr. No input/reply or argument values are shown.

A per-user advisory lock in the existing private, user-owned XDG_RUNTIME_DIR
is held throughout model and app execution. A second launch reports that the
app is already running. It never kills the first app. The persistent 0600 lock
file is intentionally kept; the OS releases its lock when the launcher exits.
An unsafe/missing runtime directory is an error rather than a fallback into a
shared directory. Stale model listeners after forced launcher termination are
still handled by refusing the occupied port, not by killing an unknown process.

Lifecycle and shortcut tests now include lock contention/release, configuration
validation before spawn, localized desktop discovery, idempotent installation,
symlink/unrelated-file refusal and Exec paths with quotes/spaces/metacharacters.


Existing directory permissions are preserved. Group-writable desktop directories
(such as 0775) are accepted only when their group is the current user's primary
group, its explicit members contain only that user, and no other account in the
system account database has that primary group. Shared-group or world-writable
directories and symlink destinations are refused. Account/group lookup failures
also refuse the group-writable directory; the installer does not chmod it.


For an existing IBus/XIM session, optionally add `--input-method ibus` to the
shortcut installer. This prefixes the desktop command with
`/usr/bin/env XMODIFIERS=@im=ibus` before the selected venv Python. It sets no
GTK input module and does not install or start IBus. Omitting the option keeps
the normal launch command. The tested Pi uses IBus Hangul and custom Squeekboard
layouts; see [Korean touchscreen setup and acceptance](verification/KOREAN_INPUT_20261114.md).
This is an opt-in configuration for that dedicated touchscreen session.
