# SparkFun DEV-14809 documented alternative (not adopted)
Checked 2026-10-21. User conditionally selected OpenIdea; this alternative requires explicit selection, not silent replacement. No purchase or contact.

## Sources
- Official product: https://www.sparkfun.com/sparkfun-i2s-audio-breakout-max98357a.html
- Official schematic: https://cdn.sparkfun.com/assets/a/7/4/2/d/SparkFun_I2S_Audio_Breakout.pdf
- Official hardware source: https://github.com/sparkfun/I2S_Audio_Breakout/tree/4b6487e40ee022b4924a7f498bb211c3212f24e1/Hardware
- Parent identified Korean retailer RobotScience RS-012803: https://m.robotscience.kr/goods/view?no=12803 ; parent separately verifying domestic stock display of one, ₩14,600 VAT included. This report does not independently certify stock or reserve inventory.
- Downloaded linked official GitHub repository read-only; XML .brd and .sch available. CDN ZIP returned HTTP403 and was not retried. GitHub is the separately linked public manufacturer source.

## Official Eagle geometry, mm
Coordinates use original Eagle board frame: origin at lower-left outer envelope, x right, y up, component-side view.
- Outline envelope x0–20.32, y0–20.32; rounded corners radius1.27.
- J2 single-row header at x1.27, 2.54 pitch. Physical holes drill1.016, pad diameter1.8796.
- Eagle J2 pads: 1 LRCLK at(1.27,17.78); 2 BCLK(1.27,15.24); 3 DIN(1.27,12.70); 4 GAIN(1.27,10.16); 5 SD(1.27,7.62); 6 GND(1.27,5.08); 7 VDD(1.27,2.54).
- Mounting-hole centres(17.145,17.145),(17.145,3.175), drill3.302. Spacing13.97.
- Speaker terminal J1 has OUT+ at(17.78,8.409940625), OUT− at(17.78,11.909940625), drill1.2 and pitch3.5.
- Heights and fitted connector variant still require source/physical verification. Manufacturer design geometry does not prove retailer's revision; compare received product.

## Schematic / net verification
IC1 MAX98357A. GAIN net connects only IC pin2 and J2 pad4: unconnected default9dB. Supply bypass C1=10µF and C2=0.1µF.

SD net connects IC pin4, J2 pad5, JP1 centre, and JP2 pad1. JP2 is normally closed MONO jumper; its other side connects through R2=1MΩ to VDD. This positively establishes default mono pullup rather than guessing from appearance.

JP1 is normally open 3-pad selector: one outer pad VDD (left channel), other through R1=300kΩ to VDD (right channel); cut MONO JP2 before configuring discrete channel. Keep factory mono setup for planned mono speaker. Existing external open-drain shutdown can pull SD low; check default mute and software polarity.

## Change impact versus selected OpenIdea
Same seven logical signals and ordering when traversed from VDD end. Existing carrier J6 sequence1VIN,2GND,3SD,4GAIN,5DIN,6BCLK,7LRC matches reversed Eagle J2 numbering, so net mapping can be preserved with deliberate geometric orientation. Never import Eagle numbering unchanged into carrier pin numbering.

The SparkFun module requires a20.32mm-square body envelope, known header-edge offset1.27mm, and its documented mounting holes/terminal placement. OpenIdea remains dimensionally undocumented. Update module courtyard, collision checks, connector orientation, and enclosure heights before any substitution. Do not assert mechanical drop-in compatibility even though signal order matches.
