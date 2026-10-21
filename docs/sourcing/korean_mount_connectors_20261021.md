# Korean-retailer connector sourcing, 2026-10-21

## Result and limits
No fully proved 25 mm Pi-PCB-to-carrier-PCB assembly was found. Do not substitute total pin length or connector height for board spacing. No purchases, cart changes, or seller contacts occurred.

## Sensor sockets, manufacturer-supported cutting route
- Adafruit 1542, 1×36 right-angle female header, five strips per pack.
- Domestic retailer: https://www.devicemart.co.kr/goods/view?no=15818702
- Listing: KRW 9,900 including VAT; overseas preparation 2 weeks. No domestic stock count verified. Data from search-index rendering; direct opening timed out.
- Manufacturer: https://www.adafruit.com/product/1542
- Drawing: https://cdn-shop.adafruit.com/datasheets/P1542.pdf
- Manufacturer explicitly permits manual cutting and recommends sacrificing one socket by cutting through its middle. This supports making 1×5 and 1×6 sockets; this evidence does not transfer to generic DeviceMart no12499.
- Drawing exists but its dimensions were not reliably extracted in this pass; mating and courtyard still require drawing inspection.

## Exact 5/6-pin right-angle alternative
- Samtec SSW-105-02-G-S-RA, 1×5 2.54 mm, https://www.digikey.kr/ko/products/detail/samtec-inc/SSW-105-02-G-S-RA/1112498 . Indexed page indicated 300 stock, factory 1,355; not verified Korea warehouse stock.
- Samtec SSW-106-02-G-S-RA, 1×6 2.54 mm, https://kr.element14.com/samtec/ssw-106-02-g-s-ra/receptacle-2-54mm-r-a-single-6way/dp/1668357 . Indexed page indicated 268 UK stock, 3–4 working days, KRW 2,597 before taxes/fees. Current checkout not verified.
- Manufacturer: https://www.samtec.com/products/ssw-106-02-g-s-ra
- Series drawing: https://suddendocs.samtec.com/prints/ssw-1xx-xx-xxx-x-xx-xxx-xx-mkt.pdf
- Catalog: https://suddendocs.samtec.com/catalog_english/ssw_th.pdf
- Single-row body cross-section 2.41 mm; mating direction body length 8.51 mm; -02 RA solder-tail length 2.54 mm. Insertion depth 3.68–6.35 mm. Use the manufacturer drawing for placement; these are not generic KiCad footprint guarantees.

## LCD 1×14 documented alternative
- Samtec SSW-114-01-T-S. Domestic retailer https://www.devicemart.co.kr/goods/view?no=10350558
- KRW 3,608 including VAT; purchase-available quantity 314; preparation 4–5 days. Explicit overseas-purchase item, not proved domestic inventory. Indexed result is 2 months crawled; recheck before procurement.
- SSW catalog/drawing links above establish body 8.51 mm, -01 straight solder tail 2.64 mm, insertion 3.68–6.35 mm, pitch 2.54 mm. 14-pin body length nominal = 14×2.54+0.51 = 36.07 mm.
- For a 12 mm face-to-face PCB gap, insertion is H_socket + H_male_body + L_male_exposed −12.
- Conditional example, NOT measured LCD: with 8.51 mm socket, 2.54 mm male insulator and 6.00 mm exposed male pin, insertion =5.05 mm, inside the catalog range. Male-header geometry, mechanical tolerances and 12 mm spacers must be verified before freezing this assembly.
- Generic LCD alternative: BOOMELE 2.54-1*14P https://eleparts.co.kr/goods/view?no=18580343 ; KRW300 incl VAT per piece, MOQ5, average9 working days but contradictory24-hour label. Height/insertion not verified, so inferior to documented Samtec for mechanical design.

## GPIO 2×20 candidate, not a validated25 mm assembly
- Adafruit1979 https://www.devicemart.co.kr/goods/view?no=15820236
- KRW5,940 including VAT; overseas2-week preparation. Manufacturer https://www.adafruit.com/product/1979
- Manufacturer prose describes the female header part as23mm tall, while technical details list overall dimensions5×51×23mm and pin length10mm. This is ambiguous without a dimensioned drawing; do NOT treat23mm as verified plastic-body height or derive25mm from it. Pi header seating/insertion geometry and tolerances also remain unspecified. No combination was promoted as approved.
- Generic WM1803 GPIO extension https://wonmaker.cafe24.com/product/라즈베리파이용-2x20-gpio-연장-핀헤더-소켓-wm1803/114/category/23/display/1/ has no dimensional/insertion evidence; displayed sold-out controls. Do not use to fix25mm geometry.
