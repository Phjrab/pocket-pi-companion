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

## Direct recall in Korean

Each character also keeps up to five short values in RAM for the current
session. These are the most recent things the user explicitly said they
made, ate, received, bought or liked. A value is one word of up to 24
Korean syllables, Latin letters or digits. This compact index survives
eviction from the four-turn transcript. Closing a web session or clearing
that memory discards the values. A different browser session has its own
index.

For example, after “오늘 처음으로 혼자 김밥을 만들었어!”, asking “아까 내가 만든 음식이 뭐였지?”
looks up 김밥 locally. “아니, 김밥이 아니라 주먹밥을 만들었어.” replaces it.
“내가 만든 음식은 잊어 줘.” removes that value. Earlier messages can still
appear in the short on-screen transcript, but the model's next context
starts after the withdrawal. The app only uses the index for supported
direct questions. It never appends the index to a provider prompt.
Other wording can still go to the chat model. The index groups values by
action, so it cannot distinguish several meals, dates or objects for one
action.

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
