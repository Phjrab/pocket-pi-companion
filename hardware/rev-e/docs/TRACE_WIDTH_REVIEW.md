# REV E trace and power-path review

Measured from the routed REV E native PCB. No current rating is certified by a DRC pass.

## Stack and widths

Four copper layers: F.Cu / In1.Cu solid GND / In2.Cu signal-and-power / B.Cu. Board thickness1.6mm. Calculations assume35µm finished copper on all used layers and25µm through-via plating; these are fabrication-review assumptions, not a selected factory stack.

| Net | Actual width and aggregate length | Layer use | Vias |
|---|---|---|---|
| +5V | 0.35mm: 9.560mm; 1.0mm: 7.583mm | F.Cu:0.35: 9.560mm; F.Cu:1.0: 7.583mm | 0 |
| AMP_5V | 1.0mm: 77.635mm | F.Cu:1.0: 54.958mm; B.Cu:1.0: 22.677mm | 1 |
| +3V3 | 0.6mm: 185.286mm | F.Cu:0.6: 81.741mm; B.Cu:0.6: 100.885mm; In2.Cu:0.6: 2.660mm | 3 |
| LCD_VCC | 0.6mm: 22.851mm | F.Cu:0.6: 22.851mm | 0 |
| GND | 0.5mm: 11.773mm | F.Cu:0.5: 11.773mm | 11 |

Power and GND vias are1.00mm diameter /0.50mm drill. Signal vias are0.65/0.30mm; signal tracks remain0.20mm rather than being widened indiscriminately. The GND plane uses solid connections. Stored thermal settings are inactive defaults, not active narrow spokes.

The incoming5V path has a deliberately documented **0.35mm-wide,9.56mm-long GPIO escape**, then1.0mm trunk. It is not a tiny1mm neck. All mounting-hole surface-copper hardware clearance remains separately checked.

## Point-to-point copper resistance

Independent pad-contact graph measurements (single positive path, not sum of all branches):

| Path | 25°C | 60°C |
|---|---:|---:|
| Pi5V to F1 |16.561mΩ|18.822mΩ|
| F1 to amplifier J6 |34.909mΩ|39.674mΩ|
| Total positive amplifier path |51.470mΩ|58.496mΩ|
| Pi3V3 through LCD enable to LCDVCC |53.695mΩ|61.024mΩ|

The final F1-to-J6 path uses70.513mm of1.0mm track and one1.00/0.50mm via. Moving the amplifier to the edge increases the total positive copper resistance from REV D's34.094mΩ at25°C. **Do not claim every revision improves voltage drop.**

At a hypothetical1A stress current, the amplifier positive copper drop is about58.5mV at60°C. At a hypothetical0.4A LCD/sensor planning current, the LCD positive copper drop is about24.4mV at60°C. These estimates exclude F1, connector/pad-barrel contact resistance, spreading, ground return and actual load distribution. Neither planning current certifies the Pi regulator or populated system.

## Thermal/protection interpretation

Legacy IPC-2221 empirical screening gives roughly7.7°C rise for the external0.35mm section at hypothetical1A, and1.4°C for external1mm track under the same assumptions. A0.6mm section at0.4A screens about0.4°C externally or1.9°C internally. These are crude screening estimates, not validated operating temperatures or IPC-2152 qualification; real stack, planes, local components, ambient and fabrication matter.

F1 FSMD110-16-1210R holds1.1A only at23°C, approximately0.913A at40°C,0.836A at50°C and0.770A at60°C. Do not describe this warm amplifier branch as1A continuous. Its0.060Ω minimum and0.210Ω R1max are specified under particular23°C conditions and can dominate copper drop; they are not guaranteed hot resistance bounds. The correct vendor-recommended1.00×2.80mm pads at3.00mm centers remain implemented.

The new mute network adds a fewmA of supply load. Start playback at low amplitude, measure actual voltage/current/temperature and clipping, then establish a conservative continuous limit. No software volume cap or powered measurement has yet been performed.

## Sources

- TI Analog Engineer's Pocket Reference, copper resistance/1oz thickness: https://www.ti.com/seclit/eb/slyw038c/slyw038c.pdf
- TI PCB trace thermal-screening application note: https://www.ti.com/lit/an/snva766/snva766.pdf
- Fuzetec current specification/derating and land pattern: https://www.fuzetec.com/upload/downloads/1737702678App%20FSMD%201210%20R(-R)%20Series%20%5BVer.A5%5D.pdf

See `reports/trace_width_after.json` and the independent `final_power_paths.json` for actual layer/width/via evidence. CAD pass remains separate from fabrication, physical fit, powered operation and thermal release.
