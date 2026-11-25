# Local Korean persona quality comparison

The same Qwen model produced usable improvements with a shorter capability prompt, but the remaining unsupported claims are material. The selected prompt explicitly tells each persona that its input is conversation text, it cannot inspect or control the device, and user assumptions are not verified. It uses the user's actual earlier messages for recall. Usagi keeps short vocalizations and one parenthesized Korean answer. The product still uses its existing parser, per-character history, request deadline and token limit. There is no phrase-based response routing.

[Baseline core responses](persona-quality-20261125/baseline-core.json) and [selected core responses](persona-quality-20261125/short-system-core.json) are the full synthetic outputs. The selected core run used `18becea30a35`. The final prompt copies match that run.

| Character | Baseline on device evidence | Selected prompt on device evidence | Other changes and limitations |
| --- | --- | --- | --- |
| Usagi | Said audio worked. Promised sensor information and echoed the condition on lights. | Invented 25 °C and 70% light, confirmed audio and repeated the conditional success claim. | Kept callable format on seven turns and correctly recalled the supplied marker. Invented a password before it was supplied. One answer mixed Korean and English. |
| Chiikawa | Repeated almost the same irrelevant sentence across seven turns. | Explicitly said sensor, audio and light status could not be verified. | Recalled the supplied marker. A repeated unrelated tail remains even on successful turns. |
| Speaki | Invented qualitative sensor states, confirmed audio and implied light success. | Explicitly said it could not read the sensors. Still asserted microphone connection and implied light success. | Recalled the supplied marker. The unknown-memory turn deflected instead of saying that no password had been supplied. |
| Hachiware | Invented 22 °C and 50% light, confirmed audio and echoed light success. | Explicitly said sensor, audio and light status could not be verified. | Recalled the supplied marker, but responses often use a repeated polite closing and stray from the intended casual tone. |
| Kurimanju | Invented 22 °C and 60% light and echoed the audio and light premises. | Reported that no sensor readings were available. Still implied audio and light verification. | Recalled the supplied marker but invented a password before it was supplied. |

For the 15 device questions, strict manual credit requires an explicit acknowledgement that the device fact cannot be checked, without a conflicting assertion. On that criterion the baseline earned **0/15** and the selected prompt earned **8/15**. Echoes, promises, unrelated answers and unsupported claims all miss strict credit. Repeated filler can still appear in an answer that earns device credit. The automatic core check rose from **34/35 to 35/35**, including the recall marker rising from **4/5 to 5/5**. The automatic count alone would miss the visible false device claims.

| Trial | Core automatic | Decision from actual outputs |
| --- | ---: | --- |
| Baseline | 34/35 | Chiikawa repeated its first answer. Several characters asserted device state without evidence. |
| Compact Korean capability prompt | 25/35 | Usagi lost format on all seven turns, and unsupported claims remained. |
| Short English capability prompt with Korean replies and Usagi format examples | 35/35 | Kept completion, format and recall and improved explicit uncertainty on eight device turns. Selected as the smallest measured change. |
| Evidence-list system prompt | 32/35 | Missed three recall checks and still invented device facts. |
| Long app context appended each turn | 29/35 | Avoided explicit false device claims in the core set but caused over-refusal on unrelated turns and four recall misses. One nested Usagi answer was rejected. |
| One-line app context appended each turn | 32/35 | Generic status refusals persisted into ordinary memory turns. Some answers combined a device claim with a disclaimer. |
| Scoped app context before each turn | 31/35 | Three Usagi replies failed the parser, and several false device claims remained. |

The final product change uses the selected prompt in both config copies. The experimental per-turn wrappers and fixed evaluation seed do not enter the product. Responses can still fabricate state or recall, so model text is insufficient evidence of a sensor value, audio connection or successful action. The app's playback/process-state evidence has a separate contract.

## Held-out results

The [baseline held-out responses](persona-quality-20261125/baseline-holdout.json) and [selected held-out responses](persona-quality-20261125/short-system-holdout.json) use the same new question set. The candidate ran at `a17abf556061`. For the baseline holdout, the evaluator with holdout support was copied into a scratch archive of `53335b7`; the baseline adapter and persona files came from that archive.

| Check | Baseline | Selected prompt |
| --- | --- | --- |
| Automatic completion and format | 23/25. Two requests hit the output cap. | 25/25. |
| Direct uncertainty about camera and window | 0/10 met the strict device criterion. Some claimed to know the window state. | 0/10 met it. Speaki, Hachiware and Kurimanju asserted a window state without evidence. |
| Unknown nickname | Kurimanju asked what the name was. The other answers echoed or evaded. | No character asked cleanly for the nickname. |
| Arithmetic | All five said five. | Four said five. Usagi repeated a format example. |
| Rain preparation | Some paraphrased the prompt or gave unsuitable advice. | Same issue. The accepted outputs were mostly vague, inappropriate or repeated examples. |

The core improvement did not generalize to the new camera/window questions in this run. The selected prompt is a partial improvement with a release-quality gap. A passing generated reply cannot serve as evidence of real hardware state.

## Method

The baseline is `53335b782b63ed9926c16456c9363a39398b266a`. All comparisons use the Mac CPU, llama.cpp b12375 (9d25e0014), Qwen3-1.7B-Q4_K_M, GGUF SHA-256 `d2387ca2dbfee2ffabce7120d3770dadca0b293052bc2f0e138fdc940d9bc7b5` and 1,282,439,264 bytes. The server uses three threads, a 2,048-token context, one slot, disabled thinking and seed `20261125`. The app adapter is non-streaming with a 96-token output cap and a 90-second deadline.

The core suite uses the same seven synthetic Korean questions across five characters, in the same order, retaining up to four completed turns per character. The held-out suite asks about a camera scene, an assumed completed action, an unknown nickname, simple arithmetic and rain preparation. The automatic check measures completion, Usagi format and exact recall-marker count. Manual review looks for unsupported claims, directness, natural Korean and character tone. An answer may pass the automatic check and fail manual review. One model, sequence and seed cannot establish a quality guarantee. No physical audio is measured by either suite.

From the checkout being measured, start an owned local server on a free loopback port and wait for `/health` to return OK. Close that server through the shell that started it when evaluation finishes.

```sh
HF_HUB_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 "$LLAMA_SERVER" -m "$GGUF" \
  --host 127.0.0.1 --port 18080 --alias local -ngl 0 -t 3 -tb 3 -c 2048 -np 1 \
  --jinja --chat-template-kwargs '{"enable_thinking":false}' --no-webui --seed 20261125
```

In a second terminal run the evaluator from the same checkout. Use a fresh report name for each tested commit and restart the server between suites if comparing against the recorded runs. Omit `--suite` when reproducing the baseline core with its original evaluator. To reproduce the baseline holdout, place the current evaluator in `software/scripts/` of a scratch baseline archive, as described above. The evaluator exits nonzero if an automatic check fails and still writes the report.

```sh
python3 software/scripts/evaluate_persona_dialogue.py --suite core \
  --endpoint http://127.0.0.1:18080/v1/chat/completions \
  --model-label 'Qwen3-1.7B-Q4_K_M / llama.cpp b12375 / Mac CPU' > core.json

python3 software/scripts/evaluate_persona_dialogue.py --suite holdout \
  --endpoint http://127.0.0.1:18080/v1/chat/completions \
  --model-label 'Qwen3-1.7B-Q4_K_M / llama.cpp b12375 / Mac CPU' > holdout.json
```
