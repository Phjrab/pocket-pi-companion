# Third-party source and license notices

This repository contains multiple independently licensed components. Original notices and provenance are retained in the following locations:

- `hardware/rev-e/reference/adafruit3006/`: Adafruit MAX98357A Eagle source and CAD license/provenance.
- `hardware/rev-e/assembly/reference/adafruit3006/`: official Adafruit board CAD plus separately labeled terminal/header reference geometry.
- `hardware/rev-e/assembly/reference/RASPBERRY_PI_MODEL_LICENSE.txt`: Raspberry Pi official mechanical model notice.
- `hardware/rev-e/assembly/reference/KICAD_MODELS_LICENSE.md` and `hardware/rev-e/models3d/`: generic KiCad model provenance and license notices.
- Manufacturer PDFs and source manifests identify the source of mechanical dimensions. They are not claims of physical fit or current stock.
- Historical ZIPs preserve their original notices.

No blanket license is granted over third-party assets. The repository owner has not yet selected a project-wide license for newly authored material. Retain notices when redistributing permitted components and follow each source license.

## Character images (private repository)

See `software/assets/private_characters/SOURCE_CREDITS.json` for source URLs, original hashes and usage limitations. Public accessibility and private repository storage are not open licenses. Character images and rendered previews are not covered by any project-code license.

## MediaPipe hand tracking

Pocket Pi serves the MediaPipe Tasks Vision 1.2.3 browser bundle and classic-worker WASM runtime from its own Flask static directory. The upstream npm package declares Apache-2.0. Its documentation and the Apache license are included in `software/pocket_pi/web/static/hand/vendor/`. The detector loads Google's Hand Landmarker float16 model bundle, version 1. [JavaScript package](https://www.npmjs.com/package/@mediapipe/tasks-vision/v/1.2.3) · [Hand Landmarker documentation](https://ai.google.dev/edge/mediapipe/solutions/vision/hand_landmarker/web_js) · [Model download](https://storage.googleapis.com/mediapipe-models/hand_landmarker/hand_landmarker/float16/1/hand_landmarker.task)

| Vendored file | SHA-256 |
| --- | --- |
| `vision_bundle.mjs` | `fb0c02c296f44ce0cc324ba16bd646d8773eb4a7847db4019cc4d0430db7a9b5` |
| `wasm/vision_wasm_internal.js` | `2aa5fd3fdd3d8208cd7587df0bb19fb6925c4ea16a76dd025aedc1f64d6a6309` |
| `wasm/vision_wasm_internal.wasm` | `225bc06c0f51a9cf31fea0e9e0b0243e9e01fb5ef332cc1a7fa6656dbdfdaabf` |
| `hand_landmarker.task` | `fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1` |
