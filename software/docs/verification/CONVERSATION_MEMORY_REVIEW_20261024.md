# Volatile character conversation memory: VM verification

Remote baseline: e10913c395ba1de9a111b9ded4d51b3801479000.

## Scope

Adds bounded RAM-only per-character context to the existing local voice flow.
Each character retains at most four complete turns / 8,192 UTF-8 content bytes.
Only active-generation, matching-character, successfully played exchanges are
committed. Menu CLEAR_MEMORY cancels current work and clears the selected buffer;
app close clears all three buffers. No model download, cloud API, hardware contact,
PCB change, binary asset change, or persistent chat log is added.

## Results

- 10 new memory tests passed using mocked speech stages and generated tiny WAVs.
- Existing voice adapter 17 tests and HTTP lifecycle 6 tests passed in full run.
- compileall and git diff --check passed.
- Full text-only snapshot run: 80 tests, 4 failures, 1 error, 2 skips. Same five
  missing-image cases as baseline; no new failures. This is NOT a full-suite pass.
  See VOICE_HTTP_REVIEW_20261024.md for the exact missing-image test names.
- Independent review identified a completed-event/immediate-restart race.
  Extracted main-thread event draining before the next generation/snapshot and
  added a direct regression test before completion.

Covered behavior: UTF-8 bytes and turn limits independently; oversized pair
omission without truncation; complete-pair eviction; persona/history ordering;
forbidden system/tool history roles; snapshot immutability; character isolation;
duplicate and stale completion rejection; immediate next turn before UI tick;
ASR/LLM/TTS/playback failures; cancellation; clearing with late events; shutdown;
no history file in the fixture settings directory.

This verifies lifecycle and request composition, not actual language-model recall,
ASR/TTS quality, display rendering, physical audio, GPIO, or Raspberry Pi speed.
History remains untrusted conversational context: role validation is not proof of
LLM prompt-injection resistance. RAM-only is not secure memory erasure and does
not control the independently run model server's logs.

## Reproduction

```sh
cd software
PYTHONPATH=. python -m unittest discover -s tests -p test_conversation_memory.py -v
PYTHONPATH=. python -m unittest discover -s tests -p test_voice.py -v
PYTHONPATH=. python -m unittest discover -s tests -p test_voice_http_lifecycle.py -v
```
