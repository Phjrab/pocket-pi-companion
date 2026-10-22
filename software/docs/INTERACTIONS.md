# Interaction update

Desktop: click=single tap (320ms classification delay), double click=double tap, hold650ms then release=long press, drag a cumulative35pixels=pet. MENU/PTT/BACK settings still work. Calibrated Pi resistive touch emits the same down/move/up stream; actual sensor noise and gesture latency are untested. Uncalibrated touch only yields a generic touch response. No multi-touch or pressure claims.

Reaction strength0..100 persists in settings. Emotion Demo cycles happy/surprised/calm/sleepy/curious. The8-row menu fits320×240. Emotions decay linearly over4seconds (demo5seconds), then return to neutral; active dialogue/error states outrank touch/sensor reactions. Direct doubletap/hold/pet reactions outrank passive tilt/light. Cancel resets emotion and pending gestures. Character-specific emotion_map lives in persona JSON; it is project behavior, not canon.

Renderer selects a matching original-source emotion from animation.json. If unavailable it displays BASE ART plus the intended emotion name, without drawing a fake expression. Whole-image bob amplitude tracks intensity; speech/touch may gently scale the whole image. No phoneme lip sync or invented facial drawing. GIF frame durations are preserved. Current12additional GIFs (Usagi3,Chiikawa3,Speaki6) are internet uploader material, not verified official assets; source and rights notes remain required. Transparent APNG derivatives now remove source backgrounds while retaining original RGB content, props and frame timing. Originals remain unchanged. Approximately1px compression-edge halos and original offscreen clipping may remain.

Known limitations: one global frame clock, not per-gesture clip restart; physical touch classification depends on SPI/frame-loop sampling. No contact-pressure interpretation, gesture learning, sentiment inference from model text or acoustic emotion recognition. Stationary tilt can maintain a reaction while the device stays tilted. No real hardware or model inference tested for this update.

GIFs decode lazily on their first display in the UI thread; first use may briefly pause rendering (VM measured0.054..0.773s/file, Pi unknown).12GIF cached RGBA measured56.32MiB, process peak74.84MiB in independent VM review. Originals remain unchanged.

APNG update: runtime frame cache has a32MiB LRU bound, separately from decoder/transient/process overhead. Earlier56.32MiB cache measurement describes the superseded unbounded cache. Original GIFs are retained but manifests now select transparent PNG/APNG files.
