> 최신 범위 변경: 사용자가 보유한 2.4인치 TFT 터치 LCD를 사용하므로 이 문서의 LCD 후보는 구매 대상이 아니다. 아래는 대체품 조사 이력이다. 오디오 조달 판정만 현재 유효하다.

# DeviceMart LCD and audio domestic-stock audit
Checked 2026-10-21 08:02–08:05 UTC using public web and live HTTP GET. No carts, purchase, or retailer contact.

## Conclusion
No item in this subset yet qualifies as **confirmed domestic stock**. Short preparation windows and enabled purchase buttons do not prove domestic stock. The best LCD and speaker candidates below require additional origin/stock evidence, not a claim that they are unavailable.

## Potential domestic-dispatch candidates (not confirmed)
- SEENGREAT LCD ST7789V 2-inch 240×320 [220789], DeviceMart 15356269: https://www.devicemart.co.kr/goods/view?no=15356269 . SPI, IPS, Pi/Python/Arduino compatibility. KRW 12,300 before VAT / 13,530 including VAT. Live page average preparation 1–2 days; warns of roughly two additional weeks if held inventory is depleted. No positive stock quantity or explicit domestic origin found. Public HTML retained at /tmp/dm_15356269.html.
- Voltly 40mm 3W 4Ω speaker [VLT-SK007], DeviceMart 15960340: https://www.devicemart.co.kr/goods/view?no=15960340 . KRW 1,900 before VAT / 2,090 including VAT. Live GET preparation 3–4 days, enabled purchase control, no positive quantity or explicit domestic origin found. Public HTML retained at /tmp/dm_15960340.html. Web open failed twice, but ordinary HTTP GET succeeded.

## Exclude
- DFROBOT MAX98357 I2S Amplifier [DFR0954], 14624344: https://www.devicemart.co.kr/goods/view?no=14624344 . KRW 9,800 / 10,780 VAT included. Cached listing preparation one week; live HTML explicitly shows restock notification control and inventory being secured (재고확보 중). Also nonreturnable order-made/overseas notice. No confirmed domestic stock. Live HTML /tmp/dm_14624344.html.
- SparkFun MAX98357A DEV-14809, 10824349: https://www.devicemart.co.kr/goods/view?no=10824349 . KRW 15,800 / 17,380 included. Prep 1–2 days but explicitly sold out in listing. Reject.
- Adafruit MAX98357A ada-3006, 12496231: https://www.devicemart.co.kr/goods/view?no=12496231 . KRW 10,800 / 11,880 included. Explicit overseas two weeks. Reject.
- M5StickCPLUS Speaker 2 Hat MAX98357 U055-B, 15775759: https://www.devicemart.co.kr/goods/view?no=15775759 . KRW 8,800 / 9,680 included. One-week preparation and nonreturnable overseas/order-made notice; 1W integrated speaker rather than specified 3W. Reject.
- ILI9341 2.4in THL-CD02, 15454165: https://www.devicemart.co.kr/goods/view?no=15454165 . KRW 10,500 / 11,550 included. Live HTML explicitly overseas one week despite JS option stock=16. Do not misclassify that count as Korean inventory. /tmp/lcd.html.
- ILI9341 2.4in touch THL-CD13, 15454176: https://www.devicemart.co.kr/goods/view?no=15454176 . KRW 12,000 / 13,200 included. Explicit overseas one week.
- YwRobot 2in ST7789 DIS200055, 15755855: https://www.devicemart.co.kr/goods/view?no=15755855 . KRW 10,500 / 11,550 included. Explicit overseas one week.
- SMG speaker 4Ω 3W + shell THS-SPK403S, 13920233: https://www.devicemart.co.kr/goods/view?no=13920233 . KRW 3,500 / 3,850 included. 57mm; preparation4–5days but purchaseable quantity0.

## Evidence caution
Common footer text about same-day shipping for held stock appears on overseas listings too. It cannot establish domestic dispatch for a particular item. Likewise navigation label 국내재고 is sitewide, not an item label.

# Update: public catalog endpoint evidence, 08:05–08:08 UTC
New route materially improves evidence. Read-only public catalog query results saved under source_documents/catalog_*.json. These fields are catalog values, not independently verified physical warehouse counts.

## Stronger replacements
- LCD SEENGREAT [220733], no15356267: https://www.devicemart.co.kr/goods/view?no=15356267 . Catalog isforeign=N, stock=71, goods_status=normal, provider=본사. KRW12,300 exVAT /13,530 incVAT. Live page preparation1–2days, no product-specific overseas warning. Qualifies as non-overseas positive-stock catalog candidate. 240x240 rather than preferred240x320.
- Speaker Voltly [VLT-SK003], no15960339: https://www.devicemart.co.kr/goods/view?no=15960339 . Catalog isforeign=N, stock=78, goods_status=normal, provider=본사. KRW2,100 exVAT /2,310 incVAT. Live page preparation3–4days, no product-specific overseas warning.40mm4Ω3W.
- Earlier LCD220789 and speakerSK007 both catalog isforeign=N, normal, stock0, purchase limit unlimit. Their zero cannot automatically mean sold out, but positive physical stock remains unproven.

## LCD220733 technical integration warning
Official product https://seengreat.com/product/187/1-3-inch-lcd-display and wiki https://seengreat.com/wiki/67/1-3-inch-lcd-display . ST7789, SPI,3.3V,65x30mm,40pin female RaspberryPi HAT,6buttons+joystick. LCD BCM MOSI10,SCK11,CS8,DC25,RST27,BL24. Onboard buttons occupy BCM17,18,22,23,20,21; joystick5,26,19,6,13. These include all conventional I2S pins18–21. Isolate relevant connector/button signals for audio integration; do not blindly stack. It is not a small8pin bare LCD breakout.

## MAX98357 public catalog complete search
Seven results: Adafruit3006 foreignY; SparkFunDEV14809 N/stock0/purchasing; DFR0954 N/stock21/purchasing; M5U055-B N/stock46/normal; PIM541 Y/92/purchasing; PIM484 Y/98/normal; Adafruit5736 Y/100/normal. No unindexed generic MAX98357 breakout appeared.

M5U055-B still NOT confirmed domestic: specific price-block notice says order-made or overseas purchase, contradicting catalog N. KRW9,680 VATincluded; prep1week. Official docs https://docs.m5stack.com/en/hat/Hat_SPK2 confirms integrated1Wspeaker and24x18.6x13.7mm. Power specification says4.5–5.5V but official schematic https://m5stack-doc.oss-cn-shenzhen.aliyuncs.com/580/Sch_Hat_SPK2.pdf connects MAX98357 VDD to P1pin7 3.3V; P1pin1GND,pin3BCLK,pin4SDATA,pin5LRCLK. Pins2,8 labelled5V are unconnected. Resolve revision/power before wiring; don't infer5V connection.

## Alternative audio path search
PCM5102: THC-AS02/no15366652 stock0,isforeignY; Adafruit6250/no15667751 stock79,Y. UDA1334: onlyAdafruit3678/no1376567 stock64,Y. Therefore these do not produce a domestic I2S DAC+analog amp path.
PAM8403 VLT-AMP018/no15959736 catalogN stock82 normal, KRW990incVAT, preparation code3; https://www.devicemart.co.kr/goods/view?no=15959736 . Analog-input amplifier, NOT direct I2S replacement. Other VoltlyPAM8403 modules have positiveNcatalogstock but same analog limitation.

# Final bounded fallback pass, 08:09–08:11 UTC
## Best non-Pi-HAT LCD fallback found
01Studio pyBoard 1.77-inch RGB TFT LCD [MV4 LCD-1.8], no14280417: https://www.devicemart.co.kr/goods/view?no=14280417 . Price KRW9,000 exVAT /9,900 incVAT. Live product page explicitly purchaseable quantity4 (catalog search stock6, so prefer live4), preparation1–2days, catalog isforeign=N and normal sale. No product-specific overseas warning. SPI128x160 description. Back product photograph confirms ST7735S and labelled D/C,RST,CS1,SCK,MOSI,GND,3V3. Two long single-row female headers for pyBoard/pyBase, not RaspberryPi40pinHAT. Exact physical pin numbering/dimensions still need builder verification, but a suitable discrete-SPI-interface candidate rather than occupiedPiGPIOHAT.
Live HTML /tmp/dm_14280417.html; image /tmp/lcdmv.jpg. Verified image URL: https://www.devicemart.co.kr/data/goods/1/2021/12/14280417_tmp_bbf1cb0b1fa173a254614e7c023cdbf89468view.jpg .

## Bare audio IC alternative, not drop-in
CS4344-CZZ/no1058332: https://www.devicemart.co.kr/goods/view?no=1058332 . Catalog non-overseasN, stock592, normal; KRW1,300ex/1,430incVAT. Live preparation1–2days, no product-specific overseas warning. Bare10pinDAC; requires MCLK, analog amplifier and support circuitry; not a MAX98357 drop-in. Manufacturer marks discontinued: https://www.cirrus.com/products/cs4344-45-48 . Datasheet https://statics.cirrus.com/pubs/proDatasheet/CS4344-45-48_F2.pdf . No physical-layout action taken.

## Bounded search coverage
Final queries ST7735, ILI9163, CS4344, TFT LCD, MAX98357A, SPI LCD,128x160. ILI9163 empty; MAX98357A only previously identified breakouts. DFR0928/no15094891 has stock40 but unknown foreign flag and specific overseas/order-made warning, excluded. SEENGREAT Pico220685/no15356266 has Nstock62 but two-week preparation, Pico-specific128x128 adapter, not prioritized over verified4-unitMV4module. CS4344 expansionmodule EXPAUD002/no15899435 is foreignY. Search stops here as requested; no purchase/contact/layout changes.
