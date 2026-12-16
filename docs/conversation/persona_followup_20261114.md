# Persona follow-up 2026-11-14

Scoped decision record, not a replacement for the complete original-message archive.
The user asked to research each character online and improve their LLM personality.
Previously, on 2026-10-28, they confirmed the small cute meme Speaki variant rather
than the original Trickcal Spiki personality. That distinction is retained.
The user then selected Usagi's vocalizations plus parenthesized actual Korean
meaning for display, and explicitly requested excluding the entire parenthesized
meaning from TTS so only the vocalizations are spoken.

Implementation updates all three prompts and adds a Usagi-only text-to-speech
boundary. Existing display/history retain the complete original model response.
Malformed outputs fail before TTS, rather than reading meanings or empty speech.
This note summarizes decisions and makes no claim to be an exact full transcript.
