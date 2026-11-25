# Three-persona dialogue verification

The current dialogue roster is **Chiikawa, Hachiware and Usagi**. Both offline fixtures and live evaluation cover only these three.

| Suite | Mock | Real model automatic checks | Usagi format and TTS preview |
| --- | ---: | ---: | ---: |
| Core | 21/21 | 20/21 | 7/7 |
| Holdout | 15/15 | 15/15 | 5/5 |

The core failure was Chiikawa's missing recall marker. Model quality still varies. Usagi invented sensor and audio state in the core suite and often repeated a prompt example in the holdout. The holdout also included unsupported window or camera claims from other characters. Passing the format check does not make a device claim true. The separate app fact helper recognized all 15 selected direct device turns across these reports, while the other 21 questions remained eligible for the model. Helper checks measure routing in isolation. The live rows are the pure model responses.

[Core responses](persona-three-20261125/live-core.json) · [Holdout responses](persona-three-20261125/live-holdout.json)

The A6 tests cover character-specific prompts, history isolation, cancellation, rejection of unfinished replies, full Usagi display text, and the vocalization-only TTS input. Physical audio and Pi deployment are separate checks.

Both editable and packaged persona configs now contain only Chiikawa, Hachiware and Usagi, with identical bytes. Candidate selection in the evaluator and soak is the intersection of the persona config and the product registry. In a sustained run each cycle advances the starting character by one, so three modes and three characters do not lock into fixed pairs. The older five-persona verification artifacts remain evidence for their recorded revisions.

The real-model results use A6 commit `abeb2b91808170b6219e61d46ab7234c0b71bccc`. They were measured on Mac CPU with Qwen3-1.7B-Q4_K_M, llama.cpp b12375, three threads, context 2048, one slot, seed 20261125, thinking off and the packaged 96-token cap. [Server recipe](USAGI_GRAMMAR_AND_DEVICE_FACTS_20261125.md#real-llamacpp-validation). The evaluator sends the existing request grammar only for Usagi. It calls the model directly, so the app's factual replies never count as model answers. Automatic checks cover completion, formatting and recall marker count.

```sh
python3 software/scripts/evaluate_persona_dialogue.py --suite core \
  --endpoint http://127.0.0.1:18080/v1/chat/completions \
  --model-label 'Qwen3-1.7B-Q4_K_M / llama.cpp b12375 / Mac CPU' > core.json

python3 software/scripts/evaluate_persona_dialogue.py --suite holdout \
  --endpoint http://127.0.0.1:18080/v1/chat/completions \
  --model-label 'Qwen3-1.7B-Q4_K_M / llama.cpp b12375 / Mac CPU' > holdout.json
```

Each report was collected with a fresh owned server. The evaluator writes JSON even when an automatic check fails. For mock verification, omit the endpoint and label.
