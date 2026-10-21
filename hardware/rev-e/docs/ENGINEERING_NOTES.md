# REV E engineering scope

Read the project README, AMP_CONTROL_REVIEW.md, TRACE_WIDTH_REVIEW.md and mechanical_manifest.json. These supersede REV D’s amplifier-unfitted description only for the selected source-CAD REV E integration. They do not certify a purchased or powered assembly.

Main retained gates: exact 25 mm GPIO mating stack; actual LCD revision, 3V3 bypass and contact depth; conditional side-switch manufacturer match; sensor pitch and retention; pre-soldered amplifier terminal identity; cut-strip geometry and insertion; full-duplex I2S/software and power, thermal and EMI tests. No EEPROM, HAT+ certification, charger, battery input, USB soundcard or external 5 V input is added.

No case is required to locate the LCD or PCB-soldered side buttons. The exposed modules are electrically direct-mounted, but secondary retaining hardware and speaker-wire strain relief are still required before handheld/drop use. A friction-fit render is not a strength test.

The amplifier SD control has no intentional GPIO-to-amplifier DC supply path. This is not a claim that the entire module has tested powered-off isolation: I2S input leakage/back-power and rail transients remain qualification tests.
