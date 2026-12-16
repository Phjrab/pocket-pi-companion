# Persona validation — 2026-11-15 (A6, formerly A3)

Base: `c8adf1bbd39683cd61f17f3ba3ea9f76a197d377` (`feat/five-character-integration-20261115`).
Work branch: `feat/a3-persona-validation-20261115`.

## Findings and fixes

1. **Merged text path bypassed Usagi format validation.** Voice validated `vocalization (meaning)` before TTS, but local/OpenAI text accepted arbitrary malformed replies and committed them to display/history. Text now runs the same `speech_text` validation, retains the complete valid reply, and rejects invalid format without committing it. No translation, retry, or fabricated fallback was added.
2. **Voice cancellation boundary.** A provider returning after cancellation could enter TTS construction/synthesis before the next token check. Added a check immediately after the model reply. Production CommandRunner already checked the token before launching subprocesses; this closes the earlier stage boundary rather than claiming previously observed physical playback.
3. **Prompt/parser mismatch.** Usagi prompt previously allowed calls “like” Yaha/Ura while the parser accepts only Yaha/Ura. Both config copies now explicitly restrict calls to that vocabulary. Hachiware/Kurimanju now explicitly prohibit invented unprovided memories, matching the other three presets' existing rules for sensor observations, execution and memory.

## Verification

69 targeted local tests passed (Python 3.13, Mac); `git diff --check` passed.
Modules: `test_persona_validation`, `test_persona_speech`, `test_personas`, `test_conversation_memory`, `test_text_chat`, `test_chat_provider`, `test_app_voice_safety`, `test_voice_config`, `test_hachiware`, `test_kurimanju`.

Run from repository root:

```python
# PYTHONDONTWRITEBYTECODE=1 PYTHONPATH=software:software/tests python3
from pathlib import Path
import tempfile, unittest
from unittest.mock import patch
modules = ['test_persona_validation', 'test_persona_speech', 'test_personas',
           'test_conversation_memory', 'test_text_chat', 'test_chat_provider',
           'test_app_voice_safety', 'test_voice_config', 'test_hachiware', 'test_kurimanju']
with tempfile.TemporaryDirectory(prefix='a6-test-home-') as home, patch.object(Path, 'home', return_value=Path(home)):
    result = unittest.TextTestRunner().run(unittest.TestLoader().loadTestsFromNames(modules))
    assert result.wasSuccessful()
```

`Path.home` is patched to an empty temporary directory so tests using a default provider store cannot read the user's real configuration or keys. Credential-store tests use only explicit temporary stores and synthetic fixture strings. Provider connections are mocks; audio capture/playback and synthesis are mocks. CLI validation tests intentionally print usage/error messages while passing.

Regression evidence: loaded `git show c8adf1b:software/pocket_pi/app.py` as the app module in a separate process and ran the two new format/cancellation tests. Baseline produced the expected 17 assertion failures (16 invalid-format provider subcases and one TTS-entry case), zero errors. The fixed implementation passes.

Coverage includes:

- All five characters, both local and OpenAI text routing, two rounds of character switching: exact selected prompt, prior character-specific history, no other character history, complete reply retained, no TTS.
- All five mocked voice completions: full display/history, only Usagi's validated calls sent to TTS; other characters preserve their ordinary text including parentheses.
- Malformed Usagi replies: missing/multiple/full-width parentheses, empty meanings, trailing prose, wrong calls, non-text mock output; no display/history commit.
- Late text completion/error and voice completion events from old generations and other characters ignored for every character.
- Existing active cancellation, provider switch, history clear, close, duplicate completion, bounded UTF-8 memory, immutable snapshots, and failed audio-turn tests retained.
- Both persona config copies match byte for byte. Every prompt prohibits fabrication of unprovided sensor observations, execution and memory.

## Context review and limits

Model requests contain the selected system prompt, bounded completed conversation pairs, and current user text. They do not inject sensor readings, GPIO state, tool results, or action-success claims. A user claim or an earlier model reply remains conversation content, not verified device evidence. Voice's explicit Speaki cleaning intent exits before model/TTS and remains separate from model-generated text. Selected cloud provider applies to text chat; voice remains the existing local-only path.

These are routing, state isolation, format and prompt-contract checks, not proof of live-model personality quality or hallucination resistance. Sensor truthfulness cannot be guaranteed by prompt instructions alone. Existing static sensor reactions are outside the model context reviewed here.

Actual audio validation **NOT PERFORMED: microphone not connected**. No live API request, real credential read, external audio transmission, Pi access, CI execution, or remote push occurred. No full-suite result is claimed here; A0 owns Pi/performance/deployment verification and reported unrelated Mac process-permission errors and an asset-cycle test assigned to A5. No tests were relaxed for those issues.
