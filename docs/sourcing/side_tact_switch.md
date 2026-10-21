# PCB-direct side-actuated tact switch sourcing

Checked 2026-10-21. No switch is fully fabrication-qualified yet.

## Strongest domestic-stock candidate

- DeviceMart ITS-1105V (노브 길이:0.6mm), goods SKU 2215: https://www.devicemart.co.kr/goods/view?no=2215
- Existing public catalog snapshot `source_documents/catalog_ITS_1105.json`, retrieved 2026-10-21 08:08:57 UTC per file mtime: stock 28786, goods_status normal, isforeign N, provider 본사, shipping_term 1, min purchase 10 and increment 10. Price 55 KRW including VAT; cached DeviceMart brand listing shows 50 KRW excluding VAT.
- Catalog manufacturer 영성정공. Summary DIP 2PIN, 12VDC 50mA. Product photo URL from catalog: https://www.devicemart.co.kr/data/collect_img/kind_0/goods/large/4915_imgl1.gif
- All fresh DeviceMart product, image and search requests attempted during 09:23–09:27 UTC timed out or returned HTTP503. Domestic stock has snapshot evidence, not fresh checkout-level verification.

## Drawing found, mismatch prevents release

Mirrored manufacturer-style drawing has titleblock ILOSAM ELECTRONICS CO., LTD, PART NAME ITS-1105V, date JUNE 27 2003. Download: https://t1.daumcdn.net/cfile/blog/990AED405E9D9F1903?download . Linked from https://kvxlcn-0408.tistory.com/17128 . Blog describes ITS-1105VB, but embedded drawing title unequivocally reads ITS-1105V. Local PDF and rendered PNG: source_documents/ITS1105V_ilosam_mirror_drawing.{pdf,png}.

The drawing shows a true side-actuated through-hole switch with metal anchor bracket, not a panel-mounted switch:
- PCB signal holes 2 × diameter 1.0 mm, horizontal pitch 4.5 ±0.1 mm.
- Bracket holes 2 × diameter 1.3 mm, horizontal pitch 7.0 ±0.1 mm.
- Bracket row 2.5 mm behind signal row.
- Body width 7.1 mm overall, nominal central body 6.0 mm; body depth 4.0 mm; height above board 7.0 mm.
- Actuator axis 4.0 ±0.1 mm above PCB; actuator diameter 3.5 mm.
- Operating force 160 ±50 gf; travel 0.25 +0.2/-0.1 mm; general tolerance ±0.3 mm.

These dimensions are NOT released for the DeviceMart part: seller lists 영성정공 while drawing lists ILOSAM, and exact product photo/document cross-match remains unavailable. Do not silently equate manufacturer or revision. The long-nose ITS-1105VB SKU5817 must not substitute this V drawing.

## SMT alternative leads, not stock-qualified

DeviceMart NW3-A06-B6 SKU1322059 https://www.devicemart.co.kr/goods/view?no=1322059 . Brand catalog expressly states Right Angle Light Touch Switch, SMD 12VDC50mA, 4.55×1.8mm, 60KRW excluding VAT. Stock and pad drawing unavailable.

DeviceMart NW3-A03-08A SKU1322057 https://www.devicemart.co.kr/goods/view?no=1322057 . Brand catalog says Right Light Touch Switch, SMD12VDC50mA,4.6×2.5mm,70KRW excluding VAT. Stock and pad drawing unavailable.

Neither alternative is suitable for a finalized PCB footprint until verified. No purchases, carts, or seller contact occurred.
