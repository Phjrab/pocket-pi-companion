# OpenIdea ZTP50-010 conditional electrical adoption review
Checked 2026-10-21. No purchase, cart, or seller contact. Existing REV D preserved.

## Verdict
Genuine MAX98357A is electrically suitable for 5 V power / 3.3 V Raspberry Pi I2S. The exact seller module is conditionally adoptable, not fully verified: chip identity, SD/GAIN net wiring, dimensions, header pitch, and mounting geometry require sample inspection. A photograph/silkscreen cannot authenticate its silicon.

## Evidence
- Official ADI Rev16 (February 2026): https://www.analog.com/media/en/technical-documentation/data-sheets/MAX98357A-MAX98357B.pdf
- Seller: https://www.openidea.co.kr/goods/details?goodsId=55657
- Exact inspected photo: https://wy.junui.cn/data/editor/jpg/2025/06/09/a3e897c2Sa48eb7657220487a8cb5efceb9faf676j.jpg
- Photo shows purple PCB labelled MAX98357A I2S Amp, chip top marking apparently MK / BBH, and a 105-marked resistor near SD and VIN. 105 nominally denotes 1 MΩ, but its connections cannot be established from this oblique one-sided photo. No seller schematic or trustworthy dimensions found.

## IC specification checkpoints
- A = I2S; B = left-justified. Both support TDM. No MCLK needed.
- Digital audio input thresholds at 5 V: VIH minimum 1.3 V, VIL maximum 0.6 V. Thus 3.3 V I2S drive is compatible without a level shifter.
- Supply 2.5–5.5 V. Keep GPIO electrically separate from potentially 5 V configuration nodes.
- SD has internal 92–108 kΩ pulldown. Worst-case guaranteed mode regions: shutdown below 0.08 V; stereo average between 0.355 and 0.65 V; right between 0.825 and 1.245 V; left above 1.5 V. These leave guard bands around comparator tolerances.
- Gain in I2S: floating 9 dB; GND 12 dB; 100 kΩ to GND 15 dB; VDD 6 dB; 100 kΩ to VDD 3 dB.
- 4 Ω load is supported. Outputs form a bridge, not signal plus ground. Output capability at 5 V is approximately 3.2 W at 10% THD; avoid treating this distorted-power figure as clean continuous output.

## Connector contract and system implementation
Seller pad-label traversal is LRC, BCLK, DIN, GAIN, SD, GND, VIN. Consequently existing J6 logical contract 1 VIN, 2 GND, 3 SD, 4 GAIN(NC), 5 DIN, 6 BCLK, 7 LRC agrees when viewed from its opposite end. This confirms logical ordering only, not footprint orientation or dimensions.

Connect VIN to the appropriately budgeted 5 V rail and GND to common ground. Feed LRC/BCLK/DIN from the Pi's configured I2S LRCLK/BCLK/TX signals; verify the builder's chosen GPIO mapping and Linux Pi5 overlay independently. Do not confuse DIN on the amplifier with the Pi receive pin. Leave GAIN unconnected at carrier only after verifying no module strap changes the intended gain. No I2C or MCLK connection required.

## Shutdown and channel selection
If the pictured 1 MΩ resistor is verified between VIN and SD, the nominal divider at 5 V gives 0.455 V, selecting stereo average. The IC pulldown tolerance alone gives about 0.421–0.487 V, inside the guarded mono band. Include actual supply and resistor tolerance in final validation. Adding another pullup could change the channel.

Correction from the native REV D circuit: there is **no open-drain transistor**. GPIO22 drives a 1 kΩ series resistor and SS14 anode; the cathode feeds SD. GPIO22 has a 1 kΩ pulldown and SD a 10 kΩ pulldown. Enabled operation is intended to select the left channel, while low/Hi-Z normally mutes under the verified pull-network assumptions. Do not describe this as release-to-mono transistor control. An open-drain alternative would require an explicitly reviewed new circuit and boot policy, not a component already fitted.

The carrier's diode does not isolate GPIO-driven SD when the amplifier supply disappears (for example F1 trips). SD must respect VDD+0.3 V; ADI discusses approximately 2 kΩ series limiting for unequal supply/control voltages. The current 1 kΩ path has not been qualified for that fault/sequence. Confirm module SD/GAIN connections and resolve all power states before population. See the builder's complete compatibility review in `../../pi_companion_amp_review/OPENIDEA_COMPATIBILITY_REVIEW.md`. Existing REV D remains unchanged and J6 remains unfitted.

## Speaker / power acceptance checks
Connect the speaker exclusively between + and −. Never ground either terminal or use a grounded oscilloscope clip there. Choose adequate speaker power rating or digitally limit amplitude; allow roughly 0.8 A supply headroom for high output and test rail droop, thermal behavior, and clipping. Keep speaker wiring short/twisted and away from mic/logic traces. Board thermal capability and authenticity are not established by the IC datasheet.

## Required sample gates before fabrication lock
1. Verify received model/silicon and successful I2S playback; reject B-format or incompatible substitute.
2. Measure unpowered continuity from pads to IC, resistor endpoints and values, especially VIN–SD and GAIN. Document front/back photos.
3. Measure powered SD voltage with mute released and asserted; verify intended mono behavior with distinct left/right test tones.
4. Confirm mechanical outline, 7-pin pitch, hole centres, component height, socket orientation, and terminal-block clearance. Do not copy another seller's dimensions.
5. Verify Pi5 I2S software and selected GPIO map, boot mute, playback, 4 Ω speaker operation, current, and temperature.

Adafruit's reference Raspberry Pi wiring explicitly maps DIN→GPIO21, BCLK→GPIO18, LRCLK→GPIO19, VIN→5V, GND→GND: https://learn.adafruit.com/adafruit-max98357-i2s-class-d-mono-amp/raspberry-pi-wiring . This is the expected connector mapping; Pi5 software/pin-mux setup and any conflicts must still be checked for the actual design.
