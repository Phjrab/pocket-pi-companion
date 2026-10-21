# REV E hardware contract and remaining gates

BCM numbering only. SPI0 LCD CE0=GPIO8; shared SCLK11, MOSI10, MISO9. Touch uses CE1=GPIO7, IRQ17. LCD DC25, RESET24, backlight PWM23. Buttons active-low with pull-ups: PTT5, BACK6, MENU16. MAX98357A amp enable22. I2C1 SDA2/SCL3: ADXL345 0x53, BH1750 0x23. I2S BCLK18, LRCLK19, microphone data20, speaker data21. Reconcile against the repository REV E PINMAP.csv and actual module jumper addresses before connection.

The hardware adapter uses gpiozero LGPIOFactory for Pi5/RP1 and spidev for LCD/touch. It does not use legacy RPi.GPIO or remote GPIO. The LCD sends RGB565 in landscape MADCTL=0x28 at a conservative configured 16MHz; no actual panel has validated orientation, color order, power/gamma defaults or stable bus speed. Full-frame transfer is 153600bytes. Do not assume 30fps. Brightness really drives GPIO23 software PWM through the HAT backlight control circuit, not directly into a bare LED load. Do not connect speaker current to a GPIO: audio is I2S into the amp, GPIO22 only enables it.

Pi5 audio **requires a compatible full-duplex ALSA/ASoC configuration** for SPH0645 input and MAX98357A output sharing clocks. A generic single-output overlay is not proof microphone input works. No working overlay is supplied or claimed. Verify arecord -l / aplay -l, sample format, microphone channel selection, clock polarity and noise before enabling the dialogue path. The software currently requests16kHz mono; configure ALSA conversion if your hardware requires48kHz capture. Wrong/default device choice must be resolved locally. Do not overwrite boot settings blindly.

SPI/I2C device permissions and OS interfaces must already be configured. No root execution is recommended. The adapter verifies ADXL345 device ID, reads XYZ at4Hz and calculates one-axis tilt; it is not a calibrated orientation/gesture estimator. BH1750 reads after its conversion delay. Optional/missing sensors currently fail hardware initialization rather than silently pretend to work. On partial initialization and exit, amp/backlight are disabled and handles closed; test that electrically too.

## Touch calibration

Until calibration is supplied, a touch triggers a generic interaction only; it cannot choose menu rows. Side buttons remain usable. In config hardware.touch_calibration supply measured integer x_min/x_max/y_min/y_max in0..4095 plus optional boolean swap_xy/invert_x/invert_y. Example values are deliberately not guessed. Measure the panel corners under the chosen LCD rotation. The adapter maps to320×240 and clips edge noise. Resistive touch has no multi-touch; debounce350ms.

## References

- [gpiozero lgpio pin factory](https://gpiozero.readthedocs.io/en/stable/api_pins.html)
- [spidev](https://pypi.org/project/spidev/)
- [MSP2807 module](https://www.lcdwiki.com/2.8inch_SPI_Module_ILI9341_SKU:MSP2807)
- [ADXL345 datasheet](https://www.analog.com/media/en/technical-documentation/data-sheets/ADXL345.pdf)
- [Raspberry Pi configuration documentation](https://www.raspberrypi.com/documentation/computers/config_txt.html)

Documentation and protocol mocks are not substitute hardware validation.
