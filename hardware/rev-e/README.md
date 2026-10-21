# Pi Companion Carrier REV E

**90 × 60 mm, 4-layer, case-free direct-mount prototype. Adafruit #3006 is now selected and electrically integrated. NOT a fabrication, physical-fit or powered-operation release.**

REV D is preserved separately. All work and KiCad checks were performed in the cloud VM; no user computer, real Pi, purchase, reservation or fabrication was used.

## Open the project

Open `pi_companion_hat.kicad_pro` in KiCad 9. The schematic, PCB, local symbol/footprint libraries and portable model files are included. `source/design.json` is the explicit pin contract. The assembly package is delivered separately as native FreeCAD and STEP plus renders.

## What changed from REV D

- Selected Adafruit #3006 MAX98357A, using its official mono Eagle circuit and board geometry. The original board STEP is incomplete for current shipped hardware: it omits the pre-soldered speaker terminal. A separately identified terminal reference and a conservative planning envelope are included in the assembly, not passed off as exact current-vendor CAD.
- Added a directly plugged, vertical amplifier at the lower PCB edge. The microphone shifts 6.0 mm left. LCD and Pi mounting holes, 12 mm conditional LCD gap, and 25 mm Pi-to-carrier gap remain unchanged.
- J6 uses a source-dimensioned Adafruit #1542/4UCON 18166 right-angle strip cut to seven positions. Its physical row is LRC, BCLK, DIN, GAIN, SD, GND, VIN from left to right; logical J6 pad 1 remains VIN at the right. Hand-cut length and contact insertion still require verification.
- Replaced the GPIO-to-SD resistor/diode path with two DMN2056U-7 NMOS stages. The clamp is biased from the amplifier supply, not Pi 3V3. GPIO22 HIGH releases mute and explicitly selects LEFT; GAIN stays floating for the module's default 9 dB.
- Removed D1. Added Q1/Q2/R15/R16 and changed R1 to 100 Ω and R3 to 100 kΩ. GPIO22 drive must be at least 4 mA; actual boot pinmux and power transients are not hardware-tested.

## Footprint versus full assembly

The carrier is still **90 × 60 mm**, only 5 × 4 mm larger than the Pi PCB. The vertical amplifier's terminal extends beyond the carrier edge: nominal reference terminal reaches carrier Y=73.36 mm, with a planning envelope to Y=74.86 mm, before wires or access space. Do not describe the populated assembly as only 90 × 60 mm.

J6's mouth is nominally Y=60.75 mm. Moving it outside the board avoids the low socket-axis/male-collar collision that would occur at the earlier inboard position. The cut socket has a 0.55 mm nominal lateral margin to the Pi mounting hardware, and a 0.75 mm nominal collar-to-board-edge margin. The final microphone-to-cut-socket gap is only 0.53 mm nominal. Manufacturing, cut-end and seating tolerances remain important.

## Power and audio

Power only through the Pi USB-C input. No battery charger or separate 5 V input is present. The amplifier uses the fused 5 V rail; LCD logic uses the optional Pi 3V3 feed, never an assumed 5 V supply. Leave the entire LCD disconnected until its actual jumper/pinout/revision is checked.

The 1.1 A PTC rating applies at 23 °C, falling to about 0.77 A at 60 °C. Neither wider traces nor the amplifier's headline output power establish a 1 A continuous system rating. Keep initial playback low, then measure load, rail drop, clipping and temperature. Software volume limiting has not been implemented or verified.

The speaker connects only across the module's two BTL output terminals. Neither output is ground. The current pre-soldered terminal must remain in the physical model and assembly. Speaker wires exit upward outside the LCD footprint; do not tighten terminals or pull wires while the module is supported only by the header.

## Validation scope and remaining gates

KiCad ERC/DRC, pin-contract checks and model-path checks validate the editable CAD, not operation. Read `reports/`, `docs/AMP_CONTROL_REVIEW.md`, `docs/TRACE_WIDTH_REVIEW.md` and the independent review. No Gerbers are supplied for fabrication.

Before manufacturing or installing modules, resolve:
1. Actual purchased LCD/module revisions, 3V3 bypass, direct connector engagement, and the 25 mm GPIO extension assembly.
2. Exact #3006 pre-soldered terminal dimensions, #1542 hand-cut end geometry/insertion, and PCB-owned amplifier/sensor retainers and speaker-wire strain relief.
3. Side-switch seller/manufacturer drawing match and all presently provisional passive/connector purchasing entries.
4. GPIO22 boot/standby state, muted SD below 80 mV, SD−VDD during power collapse, unpowered I2S leakage/back-power, temperature corners, and fault/restart behavior.
5. Pi 5 microphone-plus-amplifier full-duplex I2S software, actual sample timing, acoustic feedback, power, thermal and EMI tests.

No EEPROM is fitted, so this is not claimed to be certified HAT/HAT+ hardware.

## Purchasing references

The selected amplifier link was supplied by the user: https://www.devicemart.co.kr/goods/view?no=15895948 . Its current seller identity/price/stock could not be verified when the page returned HTTP 503; selection of Adafruit #3006 does not certify that listing's current inventory.

The user-supplied LCD link is https://ko.aliexpress.com/item/1005006623369442.html . Select the **2.8-inch touch** option. Current page options and exact shipped revision were not directly verified. This is the newly selected purchase target, not a verified owned 2.8-inch unit.

`BOM.csv` lists PCB references and `EXTERNAL_PARTS.csv` lists modules/hardware separately. The purchase-oriented BOM distinguishes known specifications from unverified price, stock and fit; no item was ordered.

## Source attribution

- Adafruit #3006: https://www.adafruit.com/product/3006 and https://github.com/adafruit/Adafruit-MAX98357-I2S-Amp-Breakout . Original Eagle CC BY-SA attribution retained under `reference/adafruit3006`.
- Official Adafruit CAD: https://github.com/adafruit/Adafruit_CAD_Parts/tree/main/3006%20MAX98357 . Its license and the exact model scope are preserved by the assembly/model manifest.
- Socket: https://www.adafruit.com/product/1542 and https://cdn-shop.adafruit.com/datasheets/P1542.pdf . Cutting is documented, but actual cut ends and insertion are not magically exact.
- NMOS: https://www.diodes.com/datasheet/download/DMN2056U.pdf . SOT-23 G1/S2/D3.
- Amplifier IC: https://www.analog.com/media/en/technical-documentation/data-sheets/MAX98357A-MAX98357B.pdf .
- Generic package STEP models are from official KiCad libraries and are not exact manufacturer part CAD. Estimated sensor shapes and drawing-derived LCD/switch models remain explicitly distinguished.
