# REV E: compact, case-free PCB assembly

**Conditional engineering CAD only. Not fabrication, physical-fit or powered-assembly approval.**

The carrier is now90 ×60 ×1.6mm, compared with the Raspberry Pi PCB85 ×56mm. This reduces carrier area40% from REV C's100 ×90mm. The LCD directly mates to J2 and is supported by four carrier-owned posts. Side-actuated switches solder to the right edge. The light and microphone modules stand vertically on outward-facing right-angle sockets, rather than being hidden under the LCD. REV E adds the user-selected Adafruit #3006 amplifier between them and shifts the microphone 6.0 mm left. No enclosure was designed.

## Open these files

- `Companion_REV_E_CaseFree_DRAFT.FCStd`: editable FreeCAD assembly. Each object has source classification and limitations. Parameters documents the nominal stack; component positions are editable, but changing selected hardware or dimensions requires regeneration and review.
- `exports/Companion_REV_E_CaseFree_DRAFT.step`: neutral full assembly. Hidden clearance allocations and cosmetic pad rings are excluded.
- `exports/derived_kicad/`: footprint-local LCD/switch drawing models, three estimated sensor models, the official amplifier board combined with a separately identified reference terminal/header, and the drawing-derived cut socket. Source classes are recorded separately; only the amplifier board/surface components originate from its official CAD.
- `renders/`: actual CAD mesh renders, including an exploded Z-only view and genuine BREP section cuts.
- `reports/`: source-linked build, geometry, STEP round-trip and render validation.

## Size and nominal stack

The visible modeled assembly is approximately91.2 ×73.36 ×47.190mm including switch actuators, Pi port/power-button overhang, and vertical sensor PCBs. The terminal reference determines this outward extent. A separate conservative terminal planning allocation reaches Y74.86 mm and total height47.490 mm; it is not a measured current-terminal envelope. Estimated sensor front components could reach Y63.67 mm, within this larger amp allocation. Actual module components, cables, retainers and tolerances are not verified. The90 ×60mm dimension is the carrier alone, not the guaranteed finished-device envelope.

Native coordinates are X=KiCad X, Y=negative KiCad Y, Z up. Pi reference PCB top is Z0. Carrier bottom is Z25 and top Z26.6. LCD rear PCB is Z38.6 and nominal touch front Z44.2. The light-module envelope reaches Z44.37; the nominal terminal reference reaches Z44.404. The0.02mm active-area overlay is for rendering only.

Pi origin is carrier(0,0), with its normal mounting-hole alignment. The86 ×50mm LCD occupies(3.2,6.1) to(89.2,56.1), rotated90° clockwise from the declared V1.2 front view without an extra mirror. J2 pin1 is(5.2,14.59), pin14(5.2,47.61). LCD support centers are(10.12,9.1),(10.12,53.1),(86.2,9.1),(86.2,53.1).

The conditional LCD gap is12 =8.50mm socket mating-top height +8.38mm full rear header projection −4.88mm insertion. The5.84mm drawing dimension is exposed metal beyond the2.54mm collar. Actual socket contact depth and tolerance are not verified.

## Hardware restrictions

The Pi-to-carrier gap was increased from20 to25mm after checking the user's concern about LCD support fasteners above the Pi USB/LAN housings. The compact90×60mm carrier XY outline is unchanged.

The modeled LCD retention is now complete, but still an **unselected dimension-bounded hardware concept**: four ROUND female-female insulating M3 spacers,12mm long and no more than5.5mm in actual overall diameter; two6mm nominal screw shafts per spacer, one inserted upward from under the carrier and one downward from above the LCD. Each shaft engages4.4mm past its1.6mm board, leaving3.2mm between opposing tips. Threads are simplified as smooth cylinders. Actual female thread depth, strength, torque and hardware tolerance remain unresolved.

Nominal heads are5.4mm diameter and2.4mm high. The lower head is at Pi Z22.6–25mm; there is **no hanging nut, washer or stud below it**. A separate conservative check uses5.5mm overall diameter and3mm head height, at Pi Z22–25mm. The5.5mm limit includes hex corners, not just across-flats. Ordinary larger M3 heads/washers are NOT automatically compatible. Do not substitute arbitrary through-bolts or protruding studs: the clearance claim applies only to the complete stated envelope. Pi upper hardware is checked with an explicitly assumed6.2mm maximum-head/washer envelope.

`reports/lcd_support_ports.json` records every LCD support, both screw heads and both full shafts against the named official Pi port BREP, plus the3mm head sensitivity. `renders/05_lcd_support_port_section.png` shows the actual right-support plane. Measured BREP minimum clearance is6.575mm at the upper-right support overUSB2 and9.300mm at the lower-right support overEthernet. The maximum3mm-high head envelope still has5.975mm and8.700mm respectively. Left-upper and left-lower supports are42.710mm and19.340mm from the nearest port geometry. All four complete nominal hardware stacks have zero port intersection volume. An excluded hypothetical10mm downward stud intersectsUSB2, showing why arbitrary through-bolt substitution is not covered. These are nominal reference-model clearances, not measured physical fit approval.

The25mm Pi-to-carrier gap still needs an actual selected GPIO extension/stack connector that produces a25mm BOARD-TO-BOARD mating gap, not merely a25mm raw pin length. The displayed generic8.5mm underside socket alone does not bridge it. The unresolved extension allocation is hidden, not depicted as an installed verified part.

## Sensor integration and clearances

- J4/J5 use nominal right-angle female STEP models with mouths at carrierY58.03 and contact axis1.27mm above the carrier top. Sensor male pins point inward, in negative KiCad Y.
- Vertical module rear/front PCB planes are estimated at Y60.57/62.17. A possible1.5mm outward component allowance reachesY63.67; actual chips and acoustic/optical port positions are not invented as exact CAD.
- Socket tail minimum is−3.3mm relative to CARRIER TOP. Therefore nominal tip height above Pi top is26.6−3.3=23.3mm. Do not subtract3.3 from the carrier-bottom plane. At J4'sY48 row, the underlying official-model port is Ethernet, whose top is13.3mm above Pi PCB. Exact BREP distances are in the validation report.
- Vertical modules extend below the carrier edge as well as above it. Exact rear components, male-header solder side, mating depth, unsupported handling loads and PCB-owned retainers remain verification gates. No fictitious retaining brackets or sensor mounting holes were added.
- The ADXL345 estimate is low-profile: PCB underside+4mm, PCB thickness1.6mm, component allowance2.5mm, and sourced generic male pin tips+8.54mm. This is a soldered-header concept, not proof of the actual module's pin penetration or mechanical support.
- Selected USB-C/HDMI/USB/Ethernet cable overmolds and insertion/removal paths have not been modeled or physically tested.

## Selected amplifier and honest model limits

- The official Adafruit #3006 STEP is from2022, has17 valid solids, and measures17.78 ×19.05 ×2.5701 mm, with1.57 mm PCB thickness. It contains the PCB and surface components, **not the terminal or header**. The product has shipped with a pre-soldered terminal since June13,2024. That terminal is retained in this design, never silently omitted.
- The green terminal in the model is a separate simplified dimensional reference from Adafruit #724 /4UCON drawing19963, placed using the official Eagle X1 coordinates. It is **not verified as the exact current green terminal SKU**. #724 is not an additional required purchase. Its nominal8.5 mm body height is kept distinct from the10 mm planning allocation. The current product's3.0 mm catalog height must not be used as its full terminal-equipped height.
- The upright amp board occupies carrier X38.8–56.58, rear/front Y63.29/64.86, and Z−1.29–17.76 relative to carrier top. Its component face and terminal screw access face outward (+KiCadY). Speaker wire entry faces upward (+Z), beyond the LCD projection.
- J6 is a seven-contact section cut from Adafruit #1542 /4UCON18166. The drawing-derived body is2.50 mm high and8.50 mm deep; pad-row-to-mouth offset is9.86 mm nominal. The conservative manual-cut length limit is20.32 mm, not a factory seven-position length. Finish and inspect each cut piece, including continuity and isolation.
- J6 row is Y50.89 and socket mouth Y60.75. A2.54 mm male collar centered at the inferred1.25 mm contact axis reaches0.02 mm below the carrier-top plane. The whole collar is intentionally outside the carrier edge, with0.75 mm nominal edge clearance. Applying the conservative ±0.50 mm mouth-offset allowance leaves0.25 mm before additional board-edge/assembly tolerances. The superseded inward position would intersect the carrier; no hidden shim or assumed tolerance is used to excuse that.
- A named male reference is Samtec TSW-107-07-G-S:0.635 mm square pins,5.84 mm exposed mating post,2.54 mm collar and2.54 mm solder tail. **#1542 does not publish contact insertion/wipe limits**, so full seating and reliable contact remain unresolved. Do not transfer another socket manufacturer's insertion limits to this part. `reference/stack_options.md` records a separately sourced mating-pair alternative, not an automatic substitution.
- The microphone was shifted a total6.0 mm left from REV D: its PCB spans X19.0–37.0. It has0.53 mm nominal lateral clearance to the conservative amplifier cut-socket envelope. This includes the cut-end allowance, rather than silently trimming it away; physical cut and assembly tolerances remain unresolved.
- The maximum cut-socket body has only0.55 mm nominal lateral clearance to the conservative6.2 mm Pi upper hardware envelope. Actual cut outline, hardware diameter and assembly tolerance must respect this limit. This is a tight-tolerance gate, not production-fit approval.
- The amp's two2.5 mm mounting holes remain visible at carrier X41.34/54.04, Z15.22 above carrier top. **No secondary carrier-owned retainer has yet been designed. Do not tighten the terminal or apply speaker-wire forces while the module is supported only by its header.** Case support is not assumed. A retainer/strain-relief design and handling test remain necessary before practical handheld use.

## Source fidelity

1. Pi5: actual official Raspberry Pi STEP geometry, including its separate HDMI surface shells. No geometric mirroring. Material colors are grouped for legibility. MIT license and official source references are included.
2. Standard connectors and passive packages: downloaded official KiCad nominal STEP models, not exact seller-SKU manufacturer CAD. License/source manifest included.
3. LCD: geometry derived from the LCDWIKI MSP2807 V1.2 dimensional drawing. This is a NEW PURCHASE target; the actual purchased revision remains unverified. The old AliExpress option does not establish identity. Community LCD STEP is excluded.
4. Side switch: candidate ITS1105V drawing-derived geometry. Drawing maker differs from seller maker, so exact body, leads, anchors and actuator remain unverified.
5. Sensors: estimated or partially seller-dimensioned envelopes, explicitly not exact vendor CAD.
6. Adafruit amplifier: official MIT-licensed board CAD; original Eagle files separately retain their CC BY-SA attribution. The terminal and connector geometry are separately source-drawn references, not claimed as part of the old official STEP.
7. Active Cooler: user owns the official cooler, but no exact STEP was found. Its official drawing footprint and a conservative16mm mounted-height allowance are included as a hidden clearance object. The drawing's13.70mm overall height includes pushpin ends and is NOT a PCB-top mounted height. Installed renders omit that approximate block and disclose the omission.

## Electrical and physical release gates

Keep the whole LCD unplugged until its revision,3.3V bypass and I/O limits are confirmed. CAD mating geometry is not permission to power an unverified module. The actual GPIO extender, sensor connectors, side-switch equivalence, insulating hardware and component clearances must be verified. Cooler airflow, fan-wire routing, trimmed/insulated solder tails, actual cables and thermal behavior need testing.

No battery, charger or USB audio adapter is included. Power enters the Pi through USB-C. The selected Adafruit #3006 GPIO/I2S amplifier is now modeled at J6. The loudspeaker itself is still unselected and not shown installed; speaker wires, their bend envelope and strain relief are also not modeled.

The validation report distinguishes nominal BREP collision checks from real hardware approval. Expected internal lead/collar and mating-contact overlaps are listed rather than hidden. No physical fit, handling/drop, thermal, soldering or operational tests were performed.

## Regeneration

The included scripts expect the surrounding REV E KiCad project and `models3d/kicad_generic`. `prepare_pi_reference.py` additionally requires the separately downloaded official Pi STEP and regenerates the local BREP caches, including surface shells. The compact archive excludes duplicate raw Pi source and large intermediate meshes/caches; it retains the official URLs and licenses. Saved FCStd and STEP open without rebuild dependencies.

REV D, REV C and earlier enclosure files were not modified. Revalidate every hardware or parameter change; spreadsheet edits alone are not fit approval.

## PCB source binding

The build manifest preserves the mechanical-placement checkpoint hash used to create the carrier geometry. `reports/final_source_binding.json` separately binds the final native PCB hash and verifies that footprint placements and pad/drill geometry match that checkpoint; model-link or copper-only changes do not imply a different mechanical layout.
