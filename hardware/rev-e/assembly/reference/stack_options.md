# Revision E connector / stack options

Research date: 2026-10-21. Read-only sourcing; no PCB or assembly edited. All dimensions below are nominal unless noted. Keep the amplifier speaker terminal installed.

## Current preferred topology: vertical amplifier, Adafruit #1542 female

**Subsequent geometry correction:** The coordinates below were the initial proposal, not a cleared placement. A 1.25 mm female axis and 2.54 mm transverse male housing put the male housing bottom 0.02 mm below the carrier top. With mouth Y58.03, the housing overlaps the carrier ending at Y60. Do not dismiss this as tolerance. No suitable 2.50 mm male housing was quickly verified from primary dimensional evidence. Move the socket mouth strictly beyond Y60 plus an explicit tolerance/clearance allowance; the 9.86 mm row-to-mouth offset requires J6 row greater than Y50.14. For example, mouth Y60.30 gives row Y50.44, but this 0.30 mm example is not a completed worst-case tolerance calculation. Recompute amplifier coordinates after selecting the margin. The alternative Samtec female is thinner still, so its 2.54 mm TSW housing likewise needs an over-edge placement or another positively designed clearance solution.

The builder selected a seven-contact section cut from Adafruit #1542 / 4UCON drawing 18166, with the female socket facing outward at the carrier lower edge. Adafruit explicitly permits cutting this strip, sacrificing an extra socket at each cut. The drawing gives 2.54 mm pitch, 2.50 mm body thickness, 8.50 mm axial body depth, 0.64 × 0.40 mm solder tails and 3.20 ± 0.20 mm protruding tail. Derived pad-row-to-mouth offset is 8.50 + 1.16 + 0.40/2 = 9.86 mm. Thus J6 row Y48.17 gives mouth Y58.03.

A named straight male matching the proposed nominal dimensions is **Samtec TSW-107-07-G-S**, a seven-pin, single-row 2.54 mm header: 0.635 mm square post; exposed mating post 5.84 ± 0.20 mm; nominal 2.54 mm collar; nominal 2.54 mm solder tail. A fully seated collar would place the amplifier rear at Y58.03 + 2.54 = Y60.57. With a measured 1.57 mm amplifier PCB, the nominal front is Y62.14. Do not silently substitute an assumed 1.60 mm PCB.

**Unresolved engagement:** P1542 provides no minimum insertion, maximum insertion, contact-wipe requirement or specified accepted male-pin cross-section. Its 8.50 mm body depth is not a usable-insertion guarantee. Therefore #1542 + TSW is geometrically plausible, but its 5.84 mm full seating and reliable contact engagement are not proven by the published drawing. Confirm with the maker or an actual sample before hardware release. Do not apply another manufacturer's insertion limits to this socket.

Sources:
- [Adafruit #1542, including cutting instructions](https://www.adafruit.com/product/1542)
- [4UCON 18166 drawing hosted by Adafruit](https://cdn-shop.adafruit.com/datasheets/P1542.pdf)
- [Samtec TSW-107-07-G-S product](https://www.samtec.com/products/tsw-107-07-g-s)
- [TSW dimension drawing, sheets 2 and 6](https://suddendocs.samtec.com/prints/tsw-xxx-xx-xxx-x-xx-xxx-mkt.pdf)

## Fully sourced alternate vertical pair, not the current selection

**Samtec SSW-107-02-G-S-RA + TSW-107-07-G-S** provides a maker-listed mating family. SSW permits insertion from 3.68 to 6.35 mm. The male's nominal 5.84 mm post lies within that range, including its ±0.20 mm post-length tolerance. Fully seat the collar against the socket mouth; no invented spacer or floating gap is necessary.

SSW dimensions differ slightly from #1542: 8.51 mm axial housing length, 2.41 mm body thickness, 1.524 mm PCB-tail-axis offset from the rear face, 2.54 mm solder tail. Nominal J6 row Y48.00 gives mouth Y58.034 and amp rear Y60.574. Seven-position housing length is 7×2.54 + 0.51 = 18.29 mm. The horizontal mating axis is nominally 1.205 mm above the board when the side of the housing rests on it. Recalculate the pad row, body envelope and module height if choosing this alternate; it is not a placement-identical replacement for #1542.

Sources:
- [SSW-107-02-G-S-RA product](https://www.samtec.com/products/ssw-107-02-g-s-ra)
- [SSW catalog: mating families and insertion range](https://suddendocs.samtec.com/catalog_english/ssw_th.pdf)
- [SSW drawing: dimensions, Fig. 2 on sheet 2](https://suddendocs.samtec.com/prints/ssw-1xx-xx-xxx-x-xx-xxx-xx-mkt.pdf)

Engineering caution: Neither unlatched single-row connector should carry screwdriver/wire forces alone. Add a mechanical restraint tied to the carrier or mounting structure, while keeping the terminal accessible. Dimensions are not worst-case stack-up approval.

## Taller LCD fallback only

A real self-nesting socket family exists: Samtec ESQ (0.635 mm square tails). The catalog defines single-row 14-position configurations, including:
- Base ESQ-114-12-G-S: 11.05 mm body, 2.29 mm solder tail.
- Plug-in interposer ESQ-114-23-G-S: 13.59 mm body, 4.83 mm square tail.

With the interposer seated against the base and the LCD's assumed 5.84 mm post fully inserted to its 2.54 mm collar, carrier-top-to-LCD-rear = 11.05 + 13.59 + 2.54 = **27.18 mm nominal**. The two insertions are 4.83 and 5.84 mm, each within ESQ's published 3.68–6.35 mm range. This replaces the existing base socket, adds a real interposer and retains direct contact throughout. It does not create a free-air gap. The retained LCD header's actual pin section/tolerances and mounting support still require checking.

If the existing carrier socket is positively identified as Samtec SSW (8.51 mm), using that base with the same ESQ interposer would yield 24.64 mm nominal; do not claim that result for an unspecified 8.50 mm generic socket. A sole 18.67 mm tall ESQ-44 socket gives only 21.21 mm with a fully seated 2.54 mm collar, not 24–28 mm.

Sources:
- [ESQ maker product family](https://www.samtec.com/products/esq)
- [ESQ catalog, self-nesting illustration, dimensions and insertion range](https://suddendocs.samtec.com/catalog_english/esq_th.pdf)
- [ESQ dimension drawing](https://suddendocs.samtec.com/prints/esq-1xx-xx-x-x-xxx-xx-x-xx-mkt.pdf)
- [Samtec packaging list explicitly includes ESQ-114-23-G-S](https://wwws.samtec.com/technical-specifications/producttools/partspertube.aspx?series=esq)

## Amplifier height warning

Adafruit states #3006 gained a pre-soldered terminal on 2024-06-13, while the product page still lists 19.4 × 17.8 × 3.0 mm. Do not use that 3.0 mm listing as the complete modern terminal-equipped height. A flat low-profile soldered-header solution at the existing 12 mm LCD gap cannot be approved without the actual terminal envelope and bottom-side protrusions. The vertical topology removes the terminal from the LCD under-space, but its real outward envelope and service clearance still need validation.

[Adafruit #3006 revision note and current product](https://www.adafruit.com/product/3006)

