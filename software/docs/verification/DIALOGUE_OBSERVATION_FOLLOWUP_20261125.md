# Visual observation and dialogue follow-up

The selected handoff extends the existing app fact route to direct questions about objects in the user's surroundings. A camera keyword is optional. It recognizes a physical referent such as an object held in the hand or placed on a desk together with a visual query. Recalled descriptions, hypothetical scenes, calculation and explanation stay eligible for the model.

App-generated fact pairs remain in the character's visible transcript. Before a new local model request, the projection excludes a pair only when the same question would take the fact route and the stored response exactly matches that fact. It leaves other pairs and the transcript untouched.

## Matched Tk runs

The [independent baseline](dialogue-observation-20261125/baseline.json) used `4c38351d82f11264ba25bf547934d0a831e13184`. The [selected candidate](dialogue-observation-20261125/candidate.json) applied the fact hook and history projection in a scratch copy of that App. The same Tk driver sent the same 17 synthetic inputs in the same order to three characters. Both runs used the same Mac, Qwen3-1.7B-Q4_K_M GGUF, llama.cpp b12375 and seed 20261125. Each loaded a fresh owned loopback server with three threads, one slot, context 2048 and thinking disabled. The 96-token cap and explicit `stop` validation remained in place.

| Case | Baseline | Selected scratch candidate |
| --- | --- | --- |
| Direct question about the color of the user's paper | Usagi claimed it was red. | All three got the app's explicit statement that the scene could not be checked. |
| Addition with supplied paper colors | All three gave 5. Chiikawa repeated a sentence about seeing the paper. | All three gave 5. Chiikawa omitted the prior paper-specific disclaimer, but still added a generic irrelevant disclaimer. |
| Ordinary indoor activity idea | Two requests hit the output cap. Usagi suggested playing without naming an activity. | Same outcome. Both clipped responses stayed out of the transcript. |
| Character-specific recall | All three returned their own marker and no other character's. | 3/3 again. |
| Cancel and new banana question | Cancellation preserved memory. The next reply included yellow and repeated a prior sight disclaimer. | Cancellation preserved memory. The reply included yellow and a generic sight disclaimer. |

Three alternate scratch runs were rejected. Adding a short-answer instruction to all turns left one clipped response and made Chiikawa repeat the app fact through arithmetic and recall. The sampling experiment with temperature .35 and repeat penalty 1.1 recovered both non-Usagi ordinary completions, but Usagi failed the format check and another recommendation missed the indoor request. A single bounded retry after an output-limit error recovered all three ordinary completions, yet one suggestion was an outing and the later banana reply said red. These runs did not justify changing the persona prompts, sampler or retry policy.

## App integration

In A0's text and voice workers, check `device_fact_reply(text, character)` on the path that has no trusted observation records. For model-bound turns, pass `history=model_history(history, character)` to the local adapter. Retain the existing cancellation checks, full visible transcript and `speech_text` boundary. Keep the separate Usagi `character=character` grammar hook where the app already uses it.

The selected evidence is for local text in a temporary App wiring over the matching baseline. It does not establish physical observation, audio playback or behavior on Pi.
