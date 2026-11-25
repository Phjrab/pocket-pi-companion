# Character personas and dialogue

Chiikawa, Hachiware and Usagi have source-informed, unofficial Korean-language
personas. Their prompts give them distinct ways to respond.

- **Chiikawa** speaks gently and with a little shyness. The prompt encourages
  kindness and one small step when it helps.
- **Hachiware** speaks in warm, optimistic, casual Korean and can suggest a
  concrete next step.
- **Usagi** responds playfully with a short call and the full Korean meaning
  in parentheses.

Both persona config files contain the same three presets. The model receives
the selected character's `system_prompt`. The app uses `emotion_map` and
`reactions` for stage reactions and captions. Trait references are recorded
in the presets. [Packaged presets](../pocket_pi/config/personas.json) ·
[Editable defaults](../config/personas.json) · [Stage reactions](INTERACTIONS.md)

## Local and optional OpenAI dialogue

Local text chat and configured local voice both use the character's prompt.
Voice uses local recognition and the configured local TTS. With voice disabled,
the voice demo uses scripted status changes. Text chat uses the local provider
by default. To use the optional OpenAI text provider, select it in AI settings
and register an API key. [Voice setup](VOICE_BACKENDS.md) ·
[Conversation memory and provider data](CONVERSATION_MEMORY.md)

On the local paths, the app recognizes some direct questions about sensor
readings, audio status, visible scenes and device actions. Its reply explains
that it cannot verify the requested observation or action in chat. General
questions and requests about information the user supplied go to the model.
[Three-persona dialogue verification](verification/THREE_PERSONA_DIALOGUE_20261125.md)

## Usagi reply format

For the authored example `야하! (좋아, 같이 해보자!)`, the display and
conversation memory use the entire validated reply. Local TTS receives only
`야하!`. Chiikawa and Hachiware use their full replies for TTS.

Usagi's reply must start with a short call using `야하` or `우라` and put
the complete Korean meaning inside one non-empty, balanced pair of parentheses.
A compatible local llama.cpp server receives the Usagi grammar with model
requests. Both text providers and the local voice path validate the reply in
the app. A malformed reply produces an error before speech synthesis or history
commit.
