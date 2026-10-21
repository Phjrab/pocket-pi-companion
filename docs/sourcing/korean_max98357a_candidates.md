# Korean MAX98357A module sourcing, checked 2026-10-21

## Best new low-cost listing: OpenIdea ZTP50-010
- Product: https://www.openidea.co.kr/goods/details?goodsId=55657
- Listed price ₩1,820 including VAT; shipping ₩3,000 below ₩60,000 order value.
- Page offers buy/cart controls and says 1–2 days, or about one week if stock is exhausted. This is a seller lead-time statement, NOT a verified inventory count or committed dispatch date. No order/cart action performed. Update at 10:50:42 UTC: direct current HTML has NaverPay sale-state flag IN_STOCK, while the visible shipping caveat remains and quantity is not disclosed. This indicates site-level sale availability, not counted or reserved inventory.
- Seller is Korean company OpenAll, Incheon. Product title says no soldering needed, but photos show both assembled and loose-header variants; exact supplied assembly needs confirmation before choosing a socket height.
- Seller image directly inspected: https://wy.junui.cn/data/editor/jpg/2025/06/09/a3e897c2Sa48eb7657220487a8cb5efceb9faf676j.jpg
- Purple PCB silk says MAX 98357A I2S Amp. Seven pads in one row: **LRC, BCLK, DIN, GAIN, SD, GND, VIN**, from the LRC-labelled end toward VIN. Two speaker pads labelled + and − on opposite edge.
- No trustworthy module dimensions, header pitch, hole-centre geometry, or schematic supplied in inspected text/images. Do not claim it is mechanically identical to Adafruit. Chip identity/authenticity is not established by PCB silk.
- Suitable electrical-family procurement candidate, but the direct-PCB requirement means a provisional footprint must remain on manufacturing hold until sample measurement. A cable is not an approved substitute. Reserve sufficient clearance for terminal block and headers.

## Alternative listing: Higenis through Coupang
- Product: https://www.coupang.com/vp/products/7206616397
- Indexed seller listing: Higenis, Korean address in Gimpo; ₩9,090 for one, free Korea Post delivery.
- Indexed same-product detail reports 19.2 × 18.1 mm.
- Live fetch returned HTTP 403. Search index dates/arrival estimates were stale; current stock, current price, and dispatch are **not verified**. Did not bypass the access failure.
- Exact physical pin geometry was not verified for this seller. Do not transplant its dimensions to OpenIdea merely because both are generic purple modules.

## Additional retailer listing, weaker availability evidence: VCTEC
- Product: https://vctec.co.kr/product/i2s-3w-%ED%81%B4%EB%9E%98%EC%8A%A4-d-%EC%98%A4%EB%94%94%EC%98%A4-%EC%95%B0%ED%94%84-%EB%AA%A8%EB%93%88-max98357-max98357-i2s-3w-class-d-audio-amplifie/15427/
- Product 15427 / P0000WVJ: ₩8,500 VAT excluded (₩9,350 including 10% VAT), ₩3,500 delivery. Standard page delivery window 1–10 days; seller says orders not dispatched within two business days are imports.
- Extracted page contains both purchase controls and SOLD OUT image, plus stock-inquiry instructions. This is **not verified orderable stock**; do not represent it as available. No seller contacted.
- Description contains typo MAX08537, while heading/datasheet link says MAX98357. Insufficient mechanical documentation for footprint lock.

## Electrical reference and design constraints
- Official Analog Devices datasheet: https://www.analog.com/media/en/technical-documentation/data-sheets/max98357a-max98357b.pdf
- Official product: https://www.analog.com/en/products/max98357a.html
- Official breakout reference: https://learn.adafruit.com/adafruit-max98357-i2s-class-d-mono-amp/pinouts
- MAX98357A accepts I2S; MAX98357B is left-justified, so do not substitute B casually. Supply 2.5–5.5 V; 5 V power and 3.3 V I2S logic are compatible. No MCLK required.
- Use LRC/LRCLK, BCLK, DIN. GAIN/SD are configuration inputs, not I2C. SD is also channel selection; confirm generic module resistor network before assuming default mono or driving it directly from GPIO.
- Speaker output is bridge-tied Class D: connect speaker between OUT+ and OUT−, never ground either output. Minimum recommended speaker impedance 4 Ω. Do not feed output into a ground-referenced amplifier input.
- Adafruit #3006 dimensions 19.4 × 17.8 × 3.0 mm are reference-board dimensions only: https://www.adafruit.com/product/3006 . They do not certify generic module geometry or fitted terminal height.

## Decision
OpenIdea is the strongest new Korean-seller sourcing lead and the cheapest inspected listing. It has photo-confirmed seven-pin order but lacks a mechanical drawing. Keep procurement and mechanical verification as separate gates: no fabrication-ready exact module footprint should be inferred solely from this listing. No purchase, cart addition, seller contact, or AliExpress access was performed.
