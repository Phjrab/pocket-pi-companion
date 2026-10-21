# Adafruit 1542 / 4UCON 18166 independent drawing review

Inspected local P1542.png rendered from official https://cdn-shop.adafruit.com/datasheets/P1542.pdf on 2026-10-21. Drawing 18166, revision A0, units mm. Manufacturer cutting instructions: https://www.adafruit.com/product/1542 . This is a direct-PCB right-angle socket solution, not a cable.

## Nominal geometry
- PCB hole pitch 2.54; recommended hole diameter 1.02.
- Plastic body thickness, which becomes height above carrier when seated flush: 2.50.
- Body depth along mating axis: 8.50.
- Side-view 1.16 is from rear plastic face to nearest metal tail surface, not tail centerline.
- Tail cross-section 0.64 × 0.40; 0.40 is the relevant side-view thickness.
- Therefore pad-row center to rear body =1.16+0.40/2=1.36, and pad-row center to mouth =1.36+8.50=9.86.
- The mating centerline is inferred at half the body thickness,1.25 above carrier, assuming flush seating and centered aperture. The drawing does not separately tolerance the aperture centerline.
- Solder tail protrusion below seating plane3.20±0.20.
- Compared with generic mouth10.03, centerline1.27, bodyheight2.54: new nominal differences are−0.17,−0.02,−0.04 respectively. Do not preserve the generic values as manufacturer dimensions.
- General tolerance block gives .XX±0.20. Accordingly9.86 is a nominal derived dimension, not an exact guaranteed offset; worst-case arithmetic of8.50,1.16,0.40/2 gives±0.50 if that block is applied independently. Assembly seating and soldering add further uncertainty.

## Seven-position applicability and outline
Manufacturer explicitly permits manual cutting, recommending sacrifice of one socket by cutting through its middle. Seven retained contacts are therefore a supported cut-to-length use of the36-position strip. Preserve seven intact cavities, remove the sacrificed contact, inspect for damage/debris, and verify isolation/continuity.

The drawing's factory-produced length expression2.54N+0.40±0.30 evaluates to18.18±0.30 for N=7; first-to-last contact span is15.24±0.20. This length must NOT be assigned automatically to a manually cut strip. A cut through the next sacrificed cavity center may leave material extending approximately one full2.54mm pitch beyond the last retained contact rather than the nominal factory end allowance1.47mm. Saw kerf, diagonal-cutter fracture and filing determine the actual outline.

Conservative layout proposal, not a manufacturer tolerance: reserve one full2.54mm pitch past BOTH outermost retained pad centers (20.32mm total for7), plus0.50mm assembly courtyard per end. This accommodates the intended immediate-adjacent sacrificial cuts but is conditional on inspected/finished actual pieces. If space is tight, measure the cut piece and set a documented finish limit instead of assuming factory18.18mm.

Mating pin insertion depth/minimum contact engagement is NOT dimensioned in P1542; do not transfer Samtec SSW's3.68–6.35mm range to this Adafruit socket. A fully established amp-board position still requires actual male-pin geometry and insertion qualification.
