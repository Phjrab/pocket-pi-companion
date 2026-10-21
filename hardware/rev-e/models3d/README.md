# REV E model provenance

42 native model instances resolve locally. MODEL_MANIFEST.json binds each instance to its SHA256. BOM_MODEL_STATUS.csv distinguishes source types.

- Generic KiCad package models include the two SOT-23 transistors; these are nominal package geometry, not exact manufacturer CAD. Original source URLs/hashes and CC BY-SA library exception are preserved in kicad_generic.
- LCD/switch models are derived from labelled dimensional drawings. Three sensor module envelopes remain estimates; no exact vendor STEP or invented mounting holes are claimed.
- J6 amp model includes the official Adafruit3006 board/components STEP plus distinct male-header and terminal references. The official2022STEP does not contain the current pre-soldered terminal. The terminal reference is not an extra purchase item.
- J6 female socket is independently drawn from Adafruit1542/4UCON18166, with a conservative20.32mm manually cut7 envelope. Axis1.25mm is inferred, mouth9.86mm is nominal, and actual contact insertion/cutend geometry are unverified.
- Adafruit CAD MIT license is retained. Original Eagle circuit/board CC BY-SA attribution is retained in reference/adafruit3006. No unlicensed communityLCD model is used.

Current exact placement is in mechanical_manifest.json and drawing_derived/REV_E_AMPLIFIER_MODEL_COORDINATES.json. J4/J5 still use KiCad nominal horizontal sockets; these are not asserted identical toJ6's selected1542 geometry. Model appearance, pin engagement, tolerances, retention and powered function are separate questions.
