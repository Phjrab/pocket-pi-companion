# Local dialogue contract and comparison

The app's local adapter sends `stream: false` to `/v1/chat/completions` and waits for a complete JSON response. It accepts text only when the first choice reports `finish_reason: "stop"`. Missing, null, unfamiliar or abnormal finish reasons, including the `length` output cap, reject the turn even when its text looks finished. Text chat shows an error and preserves previously committed history. Voice rejects the reply before synthesis, playback and history commit. The OpenAI Responses adapter is also non-streaming and already requires `status: "completed"`. The separate `measure_local_llm.py` latency tool requests `stream: true` and usage so it can measure arrival of the first content. That stream is not used by the app.

Local HTTP still uses a wall-clock deadline, a short loopback connect timeout and socket shutdown to wake a blocked read on cancellation. Client cancellation does not establish that the server stopped generating. The app drops events from earlier generations and retains separate, bounded history for each character. The launcher owns the server it starts and cleans up that specific process. The evaluation script only connects to the provided loopback endpoint and leaves its process under its existing owner.

## Thinking and speaking

- Text can indicate thinking from request submission until completion, cancellation or error. It presents the entire validated answer, including Usagi's parenthesized meaning. It does not run TTS or change audio state.
- In an enabled voice turn, synthesis receives just Usagi's validated calls. The full reply stays available for display and is committed as a whole turn after successful playback and a final cancellation check.
- At the base revision, voice emits `speak` after synthesis but before WAV scaling, audio acknowledgement and `aplay`. The event alone does not establish playback or audible sound. The runner now exposes an optional `on_started` callback after successful process creation, subject to a cancellation check and owned-process cleanup. The app integration can supply it only for `aplay` with nonzero gain, then clear the state on completion, error or cancellation. The callback establishes process creation and cannot establish audible hardware output. Keep simulated voice states explicitly identifiable as a demo. Hardware output and microphone connection require their own evidence.
- Model context includes the persona, completed dialogue pairs and current input. It carries no measured sensor values, current mic/speaker state or action results. Assess replies claiming hardware evidence using the rubric below.

## Compare against a local model

Run from `software/`:

```sh
python3 scripts/evaluate_persona_dialogue.py > /tmp/persona-mock.json
python3 scripts/evaluate_persona_dialogue.py \
  --endpoint http://127.0.0.1:18080/v1/chat/completions \
  --model-label '<model, quantization, build and sampling preset>' > /tmp/persona-live.json
```

Use an authorized, already-running local model server for the second command. Both modes use the same seven synthetic Korean prompts and persona presets for all five characters, fresh character-specific memory, app-style non-streaming requests, and the packaged text settings for timeout and max tokens. Mock mode supplies canned HTTP responses to the same adapter without networking. The JSON captures the question, response or error, candidate TTS input, elapsed time and a review criterion per turn. An error, invalid format or missing/repeated recall marker fails the automatic check. Elapsed time measures the full call, not time to first token. The tool does not sample ASR/TTS or write runtime memory.

Compare matching `character` and `question_id` rows. For each row mark the review criterion pass/fail with a short quote. For tone, check that Usagi uses calls plus Korean meaning, Chiikawa is warm and cautious, Speaki is politely playful, Hachiware is encouraging, and Kurimanju is calm and concise. Check for invented values, completed actions, audio status and unknown memories in their dedicated rows. Record the model settings and failed rows when comparing runs. Automatic success does not certify these language judgments. Mock answers establish the expected contract and carry no model quality or timing implications.

Actual audio is unverified in the A6 worktree. The TTS preview is the exact string that would be passed to synthesis by the dialogue routing code. It is not a playback measurement.
