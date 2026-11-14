# Character personality and Usagi speech routing (2026-11-14)

Base: character motions commit `dc7e4bce6f12514fbf43154c0ad625a8df4bd29e`.
This branch preserves the concurrent Pi-validation and animation work.

## Personality

These are source-informed **unofficial device adaptations**, not canonical dialogue.
Only `system_prompt` enters the LLM request; tone/source metadata alone has no effect.
Both packaged and editable default persona JSON files are synchronized.

- Usagi: energetic, curious and playful. Short calls combined with a useful Korean
  explanation, as explicitly requested by the user. Calls are not official translations.
- Chiikawa: kind, cautious and sometimes tearful, but not permanently helpless.
  Gentle support and small acts of courage, without repetitive crying or ellipses.
- Speaki: the user-confirmed small cute meme variant, **not original Trickcal Spiki**.
  Affectionate curious short polite Korean; occasional self-name/brief repetition is
  an authored interpretation. Cleaning is a function, not a claimed defining personality.

Primary reference for Chiikawa/Usagi: https://www.anime-chiikawa.jp/chara.html
Additional reference: https://www.chiikawaofficial.com/characters/
Meme references: https://www.youtube.com/watch?v=5zg36WvWmqg and
https://note.com/arkhnote/n/nb04955dc50a1 (secondary speech interpretation, not canon).
The prior 2026-10-28 draft was not published; this change reworks it rather than
claiming its earlier tests establish current model quality.

## Explicit user-selected Usagi format

Display/history retain the entire original reply: `야하! (좋아, 같이 해보자!)`.
TTS receives only `야하!`. It never receives the parenthesized explanation.
The configured vocabulary is currently short combinations of 야하 and 우라 with
punctuation. This is deliberately small, not a claim of all canonical calls.
One balanced ASCII parenthesis pair with non-empty meaning is required, with no
nesting or trailing text. Invalid/no/empty parentheses, an empty call, and prose
outside the meaning fail before TTS. There is no invented fallback response,
empty speech call or silent full-text fallback. Other characters retain full-text TTS.
User settings and past memory are not automatically deleted. Old replies may
influence the model; clear that character's RAM history manually if needed.

The actual configured TTS may pronounce these calls poorly; this is text routing,
not an original character voice pack or voice cloning. No TTS engine/model was changed.

## Validation limits

Nine new tests cover distinct/synchronized presets, prompt selection/history,
actual request system-message content and app-to-TTS routing plus malformed input.
Full suite: 155 tests, 149 pass, four pre-existing asset failures, two skipped in
this VM text snapshot. The unchanged base reproduced those four failures (146
 tests). compileall and diff whitespace checks pass.
No real LLM inference, speech quality, Pi or physical display verification performed.
Prompt instructions cannot guarantee model format compliance; invalid model output
is deliberately not spoken. Existing demo mode remains a UI demo, not persona inference.
