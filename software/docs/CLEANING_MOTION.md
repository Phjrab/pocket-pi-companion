# Approved alternate chibi Speaki floor-cleaning motion

The user approved adding this visibly different chibi rendition after reviewing its preview (2026-10-22, response: 추가). It is an optional Speaki cleaning motion, not a replacement for existing skins, and is not mapped to Usagi or Chiikawa.

Private assets: speaki/cleaning.png (transparent APNG), cleaning-original.gif (unaltered source), CLEANING_SOURCE_CREDITS.json (source URLs, uploader, original/output SHA256 and all frame durations). Source uploader is Obsell on Tenor; original artist and redistribution permission remain unverified. User selection is not a copyright license. Do not label it official or apply the project code license to the image.

The APNG preserves87frames and2,910ms total, including original30/40ms frame timing. Screen-cleaning mode uses it for15seconds while blocking touch. BACK/Escape cancels and clears the emotion; timeout automatically returns to neutral. Favorite selection also lists cleaning for Speaki only; playing it as a favorite is an animation, not touch-blocking mode. Changing character clears the old emotion to avoid leaking the cleaning state to another skin.

Validation:56VM tests pass, including exact original/derived file hashes, all87durations,2,910ms total,32MiB cache budget, mapping isolation, favorite play, character change, cancel and automatic expiry. No real Pi or physical touch test performed. Preview is actual320×240 application rendering, not a board photograph.

Reproduce: PYTHONPATH=. python scripts/render_cleaning.py
Outputs: docs/demo/cleaning/preview.png and preview.gif. The GIF preview retains source frame delays; identical rendered frames may be coalesced by the encoder.
