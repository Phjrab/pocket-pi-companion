# MSP2807 direct-mount source review

2026-10-21. Read-only source investigation; no carrier edits.

Official source page: https://www.lcdwiki.com/2.8inch_SPI_Module_ILI9341_SKU:MSP2807

## New dimensional source

https://www.lcdwiki.com/res/MSP2807/MSP2807_Size.pdf

This one-page drawing is more complete than the old SIZE.png reproduced in the supplied technical report. It explicitly labels front, side and back. The back-view PCB text is V1.2; the report's manual photo is V1.1. Drawing title-block date is2026-04-03 and revision history lists first release2024-04-11. Do not silently merge production revisions.

Direct observations from the drawing:

- PCB portrait50 ×86 mm.
- Four holes: Ø3.20, associated land Ø4.70; horizontal center spacing44.00, vertical76.08; upper-hole offsets3.00 from PCB edges.
- Therefore nominal front-view hole centers remain(3,3),(47,3),(3,79.08),(47,79.08).
- Main header:13 ×2.54 =33.02 mm center span; first/last center offsets8.49 from side edges, row2.00 from lower edge. Front-view pin1 left, back-view pin1 right.
- Header pin1 front-view coordinate(8.49,84); pin14(41.51,84).
- Active-area43.20 ×57.60; front-view AA top offset9.30 from PCB top, horizontal offset3.40. This differs by0.15 mm from the9.45 mm derived across the uploaded report's older panel/module drawings. Prefer one declared revision's complete drawing, not mixed dimensions.
- Touch-glass and backlight width50; touch/backlight height69.20. Front-view top offset6.40.
- Side view labels PCB1.60, LCD2.30 ±0.10 without tape, tape0.50, touch1.20 and rear SMD2.20 max. Independent enlarged-image readings agree:8.38 is PCB rear to male pin tip;5.84 is exposed pin past the2.54 collar;11.17 is overall male pin length, not mating gap. The12.78 total-height arrow starts behind the touch layer. Front touch surface to male tip instead calculates5.60+8.38=13.98; preserve this1.20 difference as an endpoint/label inconsistency. Header-detail crops record the evidence.
- Unmarked tolerance±0.2 is stated. Do not infer drill plating or exact mating connector part number from this drawing alone.

## Coordinate transforms for direct mating

Define portrait front/screen-up frame: origin PCB top-left; X right, Y down; J2 at bottom.

For a socket on carrier F.Cu facing upward under a module with pins facing downward, pad centers use the same XY positions as the front-view module coordinates. Do not add an extra mirror. The backside drawing is already mirrored relative to the front.

- Landscape90°CW: (x,y) -> (86-y,x). Header x=2; pin1y8.49, pin14y41.51. Holes(83,3),(83,47),(6.92,3),(6.92,47).
- Landscape90°CCW: (x,y) -> (y,50-x). Header x=84; pin1y41.51, pin14y8.49. Holes(3,47),(3,3),(79.08,47),(79.08,3).
- Translate all coordinates by the selected LCD origin on the carrier. Socket pin labels must follow transformed pin numbers, not graphical header order alone.

Actual module male/female header, assembly side, protrusion and socket stack still require verification. Standoff height must match the actual mating header stack and engagement; an arbitrary22 mm gap with a standard short socket is not a verified direct connection.

## Altium library finding

Downloaded from https://www.lcdwiki.com/res/MSP2807/Altium_Package_library.zip . Read with KiCad9's native Altium library plugin as data.

The package contains PcbLib/SchLib files named for MSP2807, but the PcbLib contains exactly one footprint: **QD-TFT2803**, with **18 SMD pads at0.8 mm pitch** and a **50 ×69.2 mm panel outline**. Each pad is0.4 ×4.5 mm, no drills. It contains neither the14-pin main header nor the four module mounting holes.

Therefore this is a raw panel/FPC solder footprint, **not a complete module mating footprint**. It must not be used as proof of the carrier connector/holes. Parsed geometry is in library_geometry.json.

## Assembly implications

- Carrier must physically support the LCD with PCB-owned standoffs/clamps, independent of any enclosure. Connector solder joints are not sole mechanical supports.
- Side-actuated switches must be actual right-angle/side-actuated parts soldered to the carrier edge. Rotating a top-actuated switch's PCB footprint does not change its actuation direction.
- The ambient-light sensor must have a board-owned exposed location outside the LCD projection; no reliance on an optional case window. Mic acoustics likewise need a viable opening.
- Keep Pi-to-carrier clearance as an independent constraint: official active-cooler guidance suggests16 mm for a clear underside;20 mm remains a conservative project assumption for THT tails until measured. It does not determine LCD socket engagement.
- No exact physical revision, connector engagement, current budget or operational testing is established by these sources. Keep fabrication/assembly release gated.

## Direct socket engagement calculation

Let h be the selected female socket mating-top height above carrier, e be male-pin engagement, and g the LCD PCB rear-to-carrier-top clear gap. Then g=h+8.38-e. For a verified h=8.50 socket and g=12.00, e=4.88; full5.84 exposed-pin insertion gives g=11.04. These calculations require actual female-contact insertion limits and module/header tolerances before assembly approval.
