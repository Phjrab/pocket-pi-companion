# Short conversation memory

Chiikawa, Hachiware and Usagi each have a separate RAM-only buffer shared by
text chat and voice. A follow-up such as “그 책 제목이 뭐였지?” can include
the earlier book conversation when that exchange still fits in the buffer.
The text chat window shows the active character's recent exchanges.

## Limits and clearing

- Each character retains up to four complete user/assistant pairs and 8,192
  UTF-8 content bytes. Older pairs are evicted whole. An oversized pair can
  be displayed but is omitted from the buffer.
- Switching characters cancels pending dialogue. The app retains each
  character's buffer during the session and shows it again when you return.
- Choose **현재 대화 기억 지우기** in settings (`CLEAR_MEMORY` in the
  compact menu) to clear the active character's buffer and cancel pending
  dialogue. Exiting the app or changing the text provider clears all three
  buffers.
- The app keeps dialogue history in memory. Local voice uses temporary
  audio and transcription files during processing. [Voice setup](VOICE_BACKENDS.md)

## When an exchange is saved

Text chat saves a pair when the app accepts a completed, validated reply.
Local voice saves the full reply and the transcript after successful playback.
For Usagi, the stored reply includes the Korean meaning shown in the UI.
Canceled or outdated requests, failures and voice demos produce no new
pair. [Usagi reply format](CHARACTER_PERSONAS.md#usagi-reply-format)

## What gets sent

Model requests use the selected persona, recent pairs for that character and
the current message. Local text and voice model requests go to configured
loopback endpoints. The app may answer supported direct device questions
itself. Those answers can appear in history and are omitted from subsequent
local model requests.

If you select OpenAI and register an API key, a text request sends the current
message and the active character's recent pairs to OpenAI with `store: false`.
Those pairs can include transcripts and replies from local voice turns in the
same session. Voice capture, transcription and playback remain local.
The app has no automatic cloud fallback.

## Verification

Run from `software/`.

```sh
PYTHONPATH=. python -m unittest discover -s tests -p test_conversation_memory.py -v
```

The tests use generated WAV fixtures and mocked dialogue and audio backends
to check bounds, character isolation and completion behavior. A separate report
records the model evaluation. [Three-persona dialogue verification](verification/THREE_PERSONA_DIALOGUE_20261125.md)
