# Interaction-driven reactions

Motions are automatic reactions, not primarily a gallery. Manual favorites and Emotion Demo remain optional previews. Default voice remains explicitly DEMO until local microphone/ASR/LLM/TTS are configured. No sensors are simulated as real hardware.

## Event → motion

| Input | Usagi | Chiikawa | Speaki |
|---|---|---|---|
| Tap | happy | happy | happy |
| Double tap | excited | surprised* | excited |
| Pet (drag ≥35px) | happy | happy | touched |
| Hold ≥650ms, release | calm* | calm* | calm |
| Tilt >25° (connected sensor only) | surprised* | surprised* | surprised |
| Enter dark state (connected sensor only) | sleepy* | sleepy | sleepy* |
| Explicit “청소해줘” / “닦아줘” transcript | not supported | not supported | cleaning, one 2.91s cycle |
| Listening/thinking/speaking | matching manifest state | matching manifest state | matching manifest state |

*When a requested source expression is absent, renderer uses existing base-art fallback, never invents a face. This mapping is editable project behavior, not canon. Dialogue states are driven by actual local pipeline states, or visibly labelled DEMO. No sentiment or phoneme lip-sync claims.

Tap waits 320ms to distinguish double tap. Reaction intensity decays over four seconds and returns to neutral/base idle. Higher priority direct doubletap/hold/pet outranks sensor reactions; dialogue/error outranks reactions. Repeated same emotion does not restart or extend the active clip. Each gesture also has a one-second acceptance cooldown. The next accepted reaction starts its source animation clock at zero. Original APNG durations/RGB/assets are not changed. Cleaning intent runs one original 2.91s cycle and returns to idle; frame sampling may skip frames on slow hardware.

## Voice request path

Microphone → existing bounded `arecord` → local Whisper ASR transcript → exact deterministic animation intent → character reaction. Recognized animation requests bypass LLM and TTS. This branch is silent animation, not synthesized spoken acknowledgement. Other transcripts continue to the configured LLM; model output is never treated as an action/tool command.

Allowed complete phrases: 청소해, 청소해줘, 청소해 줘, 닦아줘, 닦아 줘, 바닥 닦아줘, 바닥 닦아 줘, 바닥 청소해줘, 바닥 청소해 줘. Optional leading 스핔이 or 스피키, whitespace normalization, trailing `. ! ~` are accepted. Input is bounded to 40 characters. “청소하지마”, “청소가 뭐야”, quoted instructions, additional clauses and arbitrary shell text are not animation intents. No OS/file/network operation is available to this parser.

The queue checks cancellation generation and captured character against the current character. Failed recognition, missing assets, unsupported character or busy dialogue do not start the motion. Unsupported-character or missing-asset requests stay on the ordinary configured LLM dialogue path, without invoking another character's clip. Current ASR/microphone validation is mocked transcript integration testing, not real speech/hardware success.

Desktop Enter opens a clearly labelled local animation-request text box (not AI). It sends the same bounded transcript handler, useful before microphone setup. Pi speech continues through the existing PTT/listen path. Audio hardware, recording quality and latency remain unverified.

## Distinct screen cleaning utility

The explicit menu/keyboard screen-cleaning utility locks touch for 15 seconds, supports BACK/Escape cancellation, and may show cleaning artwork. A spoken/text cleaning request **does not enter this touch-lock mode**. Touch remains available during the animation, subject only to ordinary reaction priorities. Favorites are secondary manual previews and do not represent an input sensor or ASR result.

## Rendering and verification

Character-first 320×240 layout, source alpha and animation-wide bounds are retained. No source labels, fabricated eyes/mouth or per-frame scale wobble. Source and license records remain in assets/docs. APNG frame cache is bounded by a 32MiB LRU; transient decoder/process memory is additional. First source decode happens on the UI thread and may pause, especially on Pi. Physical touch timing and sensor behavior are untested.

Reproduce: `python -m unittest discover -s tests -v`, then `PYTHONPATH=. python scripts/render_reactions.py`.
`docs/demo/reactions/preview.gif` uses actual App pointer events and an injected user transcript, not manual emotion assignments. `timeline.json` records the inputs and idle/cleaning transitions. It is a 20fps software preview, not a microphone recording or change to original source timing.
