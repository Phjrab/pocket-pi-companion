# REV E amplifier control review

The selected module is Adafruit #3006. Its official mono Eagle connects SD to VDD through 1 MΩ; GAIN has no external strap. The carrier does not alter that module, but adds an explicit LEFT-select bias and default clamp.

## Circuit and static reasoning

Q1 and Q2 are Diodes DMN2056U-7, SOT-23 G1/S2/D3. Q1 drains SD to ground and is normally enabled through R15=1 kΩ from AMP_5V. Q2 drains Q1's gate to ground when GPIO22 enables it through R1=100 Ω; R2=1 kΩ holds Q2's gate low. R16=10 kΩ pulls SD from AMP_5V. R3=100 kΩ biases SD toward ground. All these resistors are ±1%.

The previous SS14 and direct GPIO-to-SD path are removed. GPIO HIGH with AMP_5V absent has no intentional DC power path into SD or the amplifier supply. GPIO LOW/Hi-Z with a non-sourcing gate state defaults Q1 on when AMP_5V is present. GPIO HIGH releases Q1 and selects LEFT. If amplifier power returns while GPIO remains HIGH, audio re-enables automatically: this is not a latched fault shutdown.

The transistor PDF lists maximum RDS(on)=85 mΩ at1.5 V, while the manufacturer's web summary labels that point1.8 V. Use the more conservative **1.8 V gate design floor**. Source: https://www.diodes.com/datasheet/download/DMN2056U.pdf and https://www.diodes.com/part/view/DMN2056U . Gate rating±8 V, drain20 V; neither is approached by nominal5.5 V circuitry.

Independent calculations using stated25 °C device limits:
- GPIO≥2.0 V gives Q2 gate≥1.815 V with resistor tolerances.
- Q2 on holds Q1 gate below0.473 mV atAMP_5V=5.5 V.
- Q1 on holds SD approximately0.048 mV, below the IC's80 mV guaranteed-shutdown boundary.
- Q1 off gives SD≥2.055 V atAMP_5V=2.5 V, including99 kΩ external/92 kΩ internal pulldowns and1 µA clamp leakage, ignoring the helpful module1 MΩ pullup. This is above1.5 V LEFT selection.
- Enable GPIO current is at most3.33 mA for3.63 V output. Configure≥4 mA drive.
- R15 dissipates at most30.6 mW; use≥0.125 W0805 resistors.

These are static calculations, not a measured guarantee over all temperatures or arbitrary GPIO states. The two bias networks also consume current beyond the IC's own shutdown/standby figures.

## Required qualification

The RP1 manual does not establish the older Raspberry Pi pull-resistance table as a Pi5 guarantee. A hypothetical50 kΩ pullup gives approximately71.7 mV at Q2 gate, but an actively driven HIGH intentionally enables audio. Verify actual GPIO22 boot/standby waveform and pinmux; do not infer guaranteed off-current solely from MOSFET threshold voltage.

The claim is limited to removal of the intentional GPIO22-to-SD/AMP_5V DC path, not complete powered-off isolation of the module. MAX98357A Rev16 p.4 permits LRCLK/BCLK/DIN from −0.3 to +6 V relative to GND, independently of VDD; 3.3 V I2S with VDD=0 therefore does not inherently exceed that listed voltage limit. However, the p.7 leakage specification is at VDD=5.5 V and does not establish powered-off Ioff/back-power behavior. Measure unpowered I2S leakage, rail lift and power transitions before release.

Do not add a large SD capacitor. Measure SD−VDD during rapid rail loss, fuse events and startup; SD must remain within VDD+0.3 V. Check muted SD<80 mV and assert mute before stopping I2S clocks. Device leakage/resistance temperature corners and actual component tolerances remain hardware tests.

The module is supplied with a pre-soldered speaker terminal in current production. The speaker is connected between BTL outputs, never to ground. GAIN floating gives9 dB; software mono playback must populate the LEFT channel or duplicate audio to both channels. Pi5 full-duplex I2S configuration and microphone timing are still untested.

Official IC source: https://www.analog.com/media/en/technical-documentation/data-sheets/MAX98357A-MAX98357B.pdf (absolute maxima, SD thresholds and channel selection). No powered hardware was tested, no purchase made, and REV D remains preserved.
