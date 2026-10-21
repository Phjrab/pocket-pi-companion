# REV E independent engineering review

Status: final frozen native/model checkpoint reviewed on 2026-10-21. CAD, pin-contract, placement and referenced-model validity checks PASS. Delivery ZIP extraction is documented separately in the package-integrity report. Fabrication, physical fit and powered operation remain on HOLD.

## Completed electrical artifact checks

- KiCad 9.0.2 ERC: zero errors and zero warnings.
- KiCad DRC with schematic-parity and all severities: zero violations, zero unconnected items and zero schematic-parity issues.
- All 145 physical electrical pads match both source/design.json and the independently exported schematic netlist. The eight additional physical footprints are non-electrical mounting holes. The schematic-only power flag is not a physical pad.
- Q1 and Q2 have G1/S2/D3 pin assignments. Q1 clamps SD to ground; Q2 discharges Q1's gate. The old D1 GPIO-to-SD conduction path is absent.
- Resistors implement the reviewed 100-ohm GPIO gate series path, 1-kilohm Q2 gate pulldown, 1-kilohm AMP_5V-to-Q1-gate bias, 10-kilohm AMP_5V-to-SD pullup and 100-kilohm SD pulldown.
- J6 physical left-to-right order is LRC, BCLK, DIN, GAIN, SD, GND, VIN. Logical pad 1 VIN is at (55.31,50.89) mm and pad 7 LRC is at (40.07,50.89) mm. GAIN remains unconnected.
- Pi, LCD, sensor, microphone and button pin contracts remain unchanged. The microphone connector pin 1 is now (21.0,48.0) mm; the amplifier connector and mute circuit change as intended. Every electrical footprint placement, value and library identity also matches source/design.json.
- The preserved REV D schematic, PCB and mechanical-manifest hashes still match the previous delivered baseline.

## Referenced 3D models and BOM

All 37 electrical footprint references have models. All 42 native model instances use project-relative paths, and the model manifest matches their actual hashes. The 20 distinct referenced STEP files were each re-imported through FreeCAD/OpenCascade, not merely checked for path existence. Every file has valid, non-null, nonzero-volume solid geometry. The corrected amplifier model has 30 solids and volume 1064.890411 mm³; the custom socket model has 15 solids and volume 429.926170 mm³. BOM schematic values and footprint identities match source/design.json.

These checks establish file validity and portability, not exact vendor fit. In particular, the official Adafruit board/component CAD is combined with separately identified header/terminal references; the current supplied terminal revision and mating geometry remain unverified.

## Mechanical scope

The custom seven-position socket uses 2.54-mm pitch and 1.02-mm drilled holes. Its specified hand-cut body envelope is a layout allowance, not a manufacturer cutting tolerance. The nominal right body edge at X57.85 lies only 0.55 mm from the stated nearby hardware edge at X58.4; the 0.50-mm courtyard leaves 0.05 mm additional nominal margin. Real cut finishing, component tolerances and assembly must be checked.

The last microphone shift places its nominal board envelope at X19.0..37.0, leaving a nominal 0.53-mm gap to the custom socket body beginning at X37.53. This corrects the previous modeled intersection, but the final full-assembly collision report is a separate check and nominal clearance is not a physical tolerance certification.

No contact-engagement depth, exact manual-cut outline, delivered terminal-block revision or full fitted stack is approved here. The #1542 drawing does not supply minimum contact engagement. Keep those assembly gates open.

## Electrical qualification limits

The two-MOSFET design removes the intentional GPIO22-to-SD/AMP_5V DC power path, not every possible unpowered-module path. It does not establish zero leakage or immunity to every transient. Actual GPIO22 boot/standby waveforms, output drive, MOSFET temperature corners, rapid amplifier-rail collapse, SD-to-VDD overvoltage, audio start/stop sequencing and full-duplex operation require hardware testing. A GPIO held actively HIGH intentionally enables the amplifier, including after AMP_5V returns.

MAX98357A Rev 16 page 4 specifies LRCLK/BCLK/DIN at −0.3 to +6 V relative to GND, independently of the separate VDD+0.3-V limit applying to SD. Thus 3.3-V I2S with VDD=0 is not inherently an input-voltage absolute-maximum violation. This does not certify zero back-power: page 7 specifies digital input leakage only at VIN=0 V, VDD=5.5 V and 25 °C, not an Ioff guarantee at VDD=0. Unpowered I2S leakage, rail injection and transients remain a powered-test gate. Source: [official MAX98357A/MAX98357B datasheet](https://www.analog.com/media/en/technical-documentation/data-sheets/MAX98357A-MAX98357B.pdf), Rev 16, pp. 4, 7.

Copper dimensions and DRC are not continuous-current or thermal ratings. Retain the fuse derating and unverified manufacturer-stack assumptions. Recompute rerouted lengths rather than copying REV D resistance/drop results.

## Updated routed power estimate

The final-row reroute has a positive amplifier copper path of 51.470 mΩ at 25 °C, or 58.496 mΩ at 60 °C. This is higher than REV D's 34.094 mΩ, not an improvement over REV D. Incoming Pi-to-fuse copper is 16.561 mΩ; fuse-to-amplifier copper is 34.909 mΩ, with 70.513 mm of 1-mm trace and one 1.00/0.50-mm via. The incoming 0.35-mm escape remains 9.56 mm. The final +3V3 route contains three 1.00/0.50-mm vias; its aggregate trace length is 185.286 mm at 0.6-mm width, including 2.66 mm on In2.Cu. The complete positive LCD copper estimate remains 53.695 mΩ at 25 °C, or 61.024 mΩ at 60 °C.

These are connected series-path estimates using 35-µm copper, 25-µm via plating and a conservative 1.6-mm via barrel. Fabrication stack, return copper, pad barrels/spreading, sockets, jumper and fuse resistance are not included or qualified. Hypothetical test currents of 1 A for amplifier copper and 0.4 A for LCD/sensor copper are screening assumptions, not allowable continuous currents.

## Evidence

- erc_final.rpt and drc_final.rpt: independently run KiCad reports.
- final_pin_audit.json: audit outcome, changes and source/native hashes.
- final_all_pins.csv: every compared electrical pin, net and physical coordinate.
- final_copper.json: independently measured routed width, layer, length and via data.
- final_power_paths.json: independently reconstructed source-to-load path estimates.
- final_hashes_and_models.json: frozen native/document/model hashes, instance transforms and BOM consistency.
- model_geometry_validation.json: actual STEP import, solid counts, volumes and bounds.

## Frozen native identifiers

- pi_companion_hat.kicad_sch: fd997c2258ef56c4bf39ae089e8b26d6d16b0ccdf599f176f5515e8ec46dcb41
- pi_companion_hat.kicad_pcb: 74bc27ec671ff46dd7cee4cd85975e61e4311924e0c48a04ac5435d9aaececaf
- source/design.json: 949f102c179719ef678a40febd39c8346d541cc7b30c9b186349bda73d7f25cc

Archive extraction and checksum/parity evidence will be recorded separately after packaging. The mechanical, powered and fabrication HOLD conditions do not change when archive checks pass.
