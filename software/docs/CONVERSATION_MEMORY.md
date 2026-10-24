# Short, local character conversation memory

The companion can now send a small amount of recent dialogue to its existing
local LLM endpoint. Previously every request contained only the persona and
current question. For example, after a completed exchange about a book, a next
question such as “그 책 제목이 뭐였지?” can include the prior exchange in context.
Whether the chosen model answers correctly still needs actual model evaluation.

## Bounds and privacy

- Each character has its own RAM-only history. Switching from Usagi to Chiikawa
  or Speaki never sends the other character's dialogue. Returning to a character
  retains its short history until explicitly cleared or the app exits.
- At most four complete user/assistant pairs and 8,192 UTF-8 content bytes per
  character are retained. The three character buffers therefore hold at most
  24,576 content bytes, excluding Python object and in-flight snapshot overhead.
- Oldest complete turns are evicted. A single pair larger than the budget is
  not remembered; it is not truncated or split. It can still be answered under
  the adapter's existing individual input/reply limits. This avoids silently
  changing Korean text or storing one side of a conversation.
- History is not written to settings, logs, JSON archives, or another persistence
  store. The existing speech pipeline still uses short-lived local WAV/text
  temporary files as documented in VOICE_BACKENDS.md; this feature adds none.
- Only the already configured numeric-loopback LLM receives history. No cloud
  fallback, telemetry, new service, automatic model download, or credentials.
  An independently configured server may retain logs or itself contact the
  network: verify its settings separately. Client-side RAM-only history does
  not guarantee server-side deletion, swap exclusion, or secure memory erasure.

## Completion and interruption behavior

The UI owns memory updates. The worker receives an immutable snapshot at the
start of a turn and only posts a completion event after successful playback.
The UI accepts the event once only if its request generation and character
still match. ASR, LLM, TTS, or playback failure does not add a pair. Cancellation,
character switching, and late events from an older request do not add a pair.
Demo conversations and direct animation commands do not create fictional chat
history. Queue overflow can discard an update rather than blocking the UI.

In SETTINGS, select CLEAR_MEMORY (second page) and activate it to forget the
current character's history. This also cancels the current request, so an
in-flight result cannot restore the cleared history. Other characters' buffers
are unchanged. Closing the app clears all buffers and blocks starting new speech
work. An already submitted local server request cannot be recalled or erased
from that server by this button.

The request layout remains persona system message, alternating historical user
and assistant messages, then current user message. History cannot supply system
or tool roles, run shell commands, or bypass the exact-match animation router.
This is a structural role boundary, not a claim that an LLM is immune to prompt
injection or always follows its persona.

## VM validation

Run from software/:

```sh
PYTHONPATH=. python -m unittest discover -s tests -p test_conversation_memory.py -v
```

Tests use generated tiny WAV fixtures and mocked ASR, LLM, TTS, and playback.
They verify byte/turn eviction, Korean UTF-8, context ordering, character isolation,
immutable snapshots, one-time completion, late generation rejection, cancel/clear,
failures before/during playback, and shutdown. No private image assets or hardware
are used in these tests. They do not establish Korean ASR/TTS quality, actual
model recall, physical speaker behavior, or Pi inference speed.
