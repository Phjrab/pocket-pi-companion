# REV D 국내몰 확대 소싱 결과

확인일: 2026-10-21. 최종 재고 표기 확인: 10:50–10:53 UTC (19:50–19:53 KST). 주문, 장바구니 변경, 재고 예약, 판매자 문의는 하지 않았다.

## 최신 선택 업데이트,11:08 UTC

사용자가 Adafruit #3006로 진행을 확정했고 DeviceMart no15895948 판매 링크를 제공했다. OpenIdea는 이제 비교 후보이며 최종 선택은 #3006이다. 다만 제공 링크는 현재 HTTP503과 검색 결과 부재로 품목/가격/재고/국내·해외조달 검증이 보류되었다. 상세는 `DEVICEMART_15895948_VERIFICATION.md`. 아래10:50–10:56 조사 내용은 당시 후보 비교 근거로 보존한다.

## 적용 범위와 판단

사용자 최신 방향에 따라 DeviceMart 전용·국내 창고 재고 전용 제약은 해제되었다. 국내 판매몰을 우선했고 해외 배송 품목은 구분했다. AliExpress 접근 차단을 우회하지 않았으며, 구매 후보의 정확한 제조사 자료를 우선했다. 기존 REV D 90×60 mm, Pi와 carrier PCB 사이 25 mm, LCD와 carrier 사이 12 mm 조건은 변경하지 않았다.

**우선 결론:** OpenIdea ZTP50-010 MAX98357A는 사이트에서 판매 가능 상태로 설정되어 있고 가격 1,820원, 배송비 3,000원이다. 실제 재고 수량은 공개되지 않았다. 진품 MAX98357A의 5 V 전원·3.3 V I2S·MCLK 불필요 조건은 충족하지만, 해당 판매 모듈의 치수와 SD/GAIN 배선은 아직 실물 확인 조건이다. 조건부 채택과 제조 승인 완료는 다르다.

## 1. I2S 앰프와 사이트 재고 표시

### 조건부 선택: OpenIdea ZTP50-010

- 판매 링크: https://www.openidea.co.kr/goods/details?goodsId=55657
- 2026-10-21 10:50:42 UTC 직접 받은 HTML: `source_documents/openidea_55657_live.html`.
- VAT 포함 1,820원, 배송비 3,000원. 사용자에게 보이는 재고/배송 문구: `1~2일 (재고 소진시 약 1주일 소요될 수 있습니다.)`.
- 같은 현재 HTML의 NaverPay 버튼 구성에 `const outStock = 'IN_STOCK'`가 있다. 이는 사이트의 판매 가능 플래그이지 공개 창고 수량이나 예약 증명이 아니다. 단순 구매버튼 존재보다 강한 판매 상태 근거이지만, ‘지금 N개 재고 확보’라고 표현할 수는 없다.
- 재고의 정확한 보고: **사이트상 판매 가능(IN_STOCK), 수량 미공개, 소진 가능성 안내 있음**.
- 정확 사진 핀 나열: LRC → BCLK → DIN → GAIN → SD → GND → VIN. 반대 끝부터 지정하면 VIN/GND/SD/GAIN/DIN/BCLK/LRC이다. 이는 전기 논리 순서이며 풋프린트 방향과 치수 확정은 아니다.
- 공식 ADI 데이터시트: https://www.analog.com/media/en/technical-documentation/data-sheets/MAX98357A-MAX98357B.pdf
- 전기 검토: `openidea_max98357a_electrical_review.md`. 핵심: A는 I2S, B는 left-justified; 2.5–5.5 V 공급; 3.3 V 논리와 호환; MCLK 불필요; 스피커는 BTL의 +/− 사이에만 연결; 현재 REV D의 SD 제어는 오픈드레인 트랜지스터가 아니라 직렬 저항·다이오드·풀다운 방식이다. 모듈 SD 저항망 및 앰프 전원 상실 시 SD 주입 전류를 검토해야 하며, 오픈드레인은 채택되지 않은 변경 대안이다.
- PCB 영향: 7핀 전기 계약은 기존 J6와 대응 가능하지만, 모듈 실측 전 직접 소켓 위치·홀·courtyard를 확정하지 않는다. 실물 치수와 연속성/저항 측정, 실제 재생 검증이 남는다.

### 재고 수량을 명시하는 국내몰 대안: RobotScience Adafruit 3006

- https://m.robotscience.kr/goods/view?no=9825
- 판매자 코드 RS-009825, Adafruit I2S 3W Class D Amplifier Breakout MAX98357A id:3006-P.
- 페이지 표기: **국내재고(In Stock) 16개**, VAT 포함 14,300원.
- 확인 수준: 검색 결과는 4일 전 수집, 열람 결과는 지난달 캐시를 표시했다. 따라서 사이트가 수량을 명시하는 것은 확인되었으나 오늘 실시간 수량으로 확정하지 않는다. 같은 판매 사이트의 다른 상품 현재 직접 조회가403이므로 보안 차단 우회는 하지 않았다.
- 제조사: https://www.adafruit.com/product/3006
- 회로/기구: https://learn.adafruit.com/adafruit-max98357-i2s-class-d-mono-amp/downloads
- 제조사 원본 Eagle: https://github.com/adafruit/Adafruit-MAX98357-I2S-Amp-Breakout ; 공식 mono STEP: https://github.com/adafruit/Adafruit_CAD_Parts/tree/main/3006%20MAX98357
- 제조사 원본 mono Eagle를 직접 검증했다. 기판 envelope17.78×19.05 mm, header2.54 mm pitch, VIN 끝부터 기존 J6 신호순서와 일치하고 SD에1 MΩ→VDD, GAIN open을 확인했다. 정확 좌표는 `adafruit3006_verified_alternative.md`. 제조사 제품 prose 표기 외형은19.4×17.8 mm로 원본 CAD와 차이가 있으므로 입고판과 대조한다. 2024-06-13부터 터미널 블록이 사전 납땜되어 출하된다고 명시한다. 사이트의3.0 mm 높이를 터미널 포함 총 높이로 사용하면 안 된다. 국내 재고의 구형/현재 조립판 여부도 확인 대상이다. 기존 설계의 터미널 블록 생략 가정과 자동 호환되지 않는다.
- 제조사 문서상 기본 mono=(L+R)/2, gain9 dB,3.3/5 V 논리 호환, MCLK 불필요이다. 모듈 회로가 없는 OpenIdea보다 기본 설정과 CAD 기준이 명확하다.
- PCB 영향: OpenIdea와 같은 IC라는 이유로 정확한 기구 풋프린트를 공유하지 않는다. 제조사 원본 CAD에 맞추어 모듈 소켓·구멍·높이를 검토해야 한다. 사용자에게 자동 교체되지 않았다.

### 재고 수량을 명시하는 국내몰 대안: RobotScience SparkFun DEV-14809

- https://m.robotscience.kr/goods/view?no=12803
- 코드 RS-012803, SparkFun DEV-14809.
- 페이지 표기: **국내재고(In Stock) 1개**, VAT 포함 14,600원.
- 확인 수준: 검색 결과는 지난주, 상세 열람 결과는 2개월 전 캐시였다. 10:52 UTC 현재 직접 HTML 재조회는 HTTP403으로 차단되어 미완료. 우회하지 않았다. ‘오늘 1개 확보’는 미검증이다.
- 제조사: https://www.sparkfun.com/sparkfun-i2s-audio-breakout-max98357a.html
- 공식 Eagle 원본 검증:20.32×20.32 mm,2.54 mm7핀열, VIN 끝부터 나열하면 기존 J6와 같은 신호 순서이다. 기본 SD는 닫힌 MONO 점퍼를 통해1 MΩ으로VDD에 연결되고 GAIN은 floating9 dB이다. 기존 신호 매핑은 유지 가능하지만 외형·핀 위치·홀을 원본에 맞춰 수정해야 하며 mechanical drop-in은 아니다. 정확 좌표와 원본 commit은 `sparkfun_dev14809_verified_alternative.md` 참조.
- RobotScience 두 상품에 해외구매 일반 안내도 함께 있으므로, 국내 수량이 떨어지면 수입 대기일 수 있다. 명시 국내 수량과 일반 수입 안내를 혼동하지 않는다.

## 2. 센서 직각 소켓

### 권장되는 문서화 경로: Adafruit 1542

- DeviceMart: https://www.devicemart.co.kr/goods/view?no=15818702
- 1×36 직각 암소켓 5개 묶음, VAT 포함 9,900원. **해외 준비 2주**이며 국내 창고 재고로 검증되지 않았다.
- 제조사: https://www.adafruit.com/product/1542
- 도면: https://cdn-shop.adafruit.com/datasheets/P1542.pdf
- 제조사가 한 접점을 희생해 잘라 쓰는 방법을 명시하므로 1×5·1×6 제작 경로가 있다. 이 사실을 범용 DeviceMart no12499의 절단 가능성으로 전용하면 안 된다.
- 대안: Samtec SSW-105-02-G-S-RA / SSW-106-02-G-S-RA. 정확 판매 링크와 도면은 `korean_mount_connectors_20261021.md`.
- PCB 영향: pitch뿐 아니라 right-angle bend 위치, mating 높이, 삽입깊이, 센서 광학/음향면 방향 및 노출 공간을 도면으로 검토해야 한다. 범용 KiCad 3D 모델만으로 적합을 확정하지 않는다.

## 3. LCD 1×14 직접 소켓

- Samtec SSW-114-01-T-S: https://www.devicemart.co.kr/goods/view?no=10350558
- 표시 VAT 포함 3,608원, 구매가능수량314, 준비4–5일. **해외 구매 품목**, 2개월 전 수집된 페이지이므로 오늘 수량 보장이 아니다.
- 공식: https://suddendocs.samtec.com/catalog_english/ssw_th.pdf
- body8.51 mm, pitch2.54 mm, 삽입깊이3.68–6.35 mm, 납땜 꼬리2.64 mm. 명목14핀 길이36.07 mm.
- 12 mm PCB 간격일 때 접촉 삽입량은 소켓 높이 + LCD 수핀 절연체 높이 + 수핀 노출길이 −12 mm. LCD 실물 수핀 치수가 필요하며 임의6 mm 핀을 사실처럼 쓰면 안 된다.
- PCB 영향: 소켓 자체 규격은 문서화되었으나 실제 LCD 조립 스택 승인 보류.

## 4. 옆누름 PCB 직결 스위치

### 원본 도면이 확실한 대안: Omron B3F-3100

- 한국 DigiKey 판매: https://www.digikey.kr/ko/products/detail/omron-electronics-inc-emc-div/B3F-3100/368365
- 열람본 표시 재고11,992개, 1개821원. 지난달 수집본이며 한국 창고 재고가 아닌 글로벌 유통 경로. 앞선 검색 캐시 수량과 달랐으므로 현재 수량 확정으로 쓰지 않는다.
- 공식 제조사 PDF: https://omronfs.omron.com/en_US/ecb/products/pdf/en-b3f.pdf
- 저장 도면: `source_documents/Omron_B3F_official.pdf`, 5페이지 `Omron_B3F_p5.png`.
- B3F-3100은 측면 조작, through-hole, 100gf, SPST-NO, 브래킷 포함형. 신호홀2개 Ø1.0±0.05 / pitch4.5±0.1 mm; 접지 브래킷홀2개 Ø1.5±0.05 / pitch7.0±0.1 mm; 두 행 사이2.5±0.1 mm. 스위치신호1/2와 브래킷접지3/4를 구별한다.
- 기존 ITS1105V 참고 도면 앵커 Ø1.3 mm와 달라 **drop-in이 아니다**. PCB홀·패드·courtyard·실크 변경 필요. 원본 도면의 전체 브래킷 외형을 사용해야 한다.
- 기존 ITS1105V no2215는 판매자 영성정공과 확보 ILOSAM 도면 표기가 달라 정확품 도면 대응이 보류되었다. 사진만으로 제조사 일치가 해소되지 않았다. 기존 ITS 도면의 4 mm 플라스틱 깊이를 전체 몸체 깊이로 사용하지 않는다. 전체 브래킷 깊이는7.15 mm이다.

## 5. Pi GPIO 25 mm PCB 간격

- Adafruit1979 국내 판매 링크: https://www.devicemart.co.kr/goods/view?no=15820236
- 5,940원 VAT 포함, 해외 준비2주. 제조사: https://www.adafruit.com/product/1979
- 제조사 prose의23 mm female-header 높이와 전체규격5×51×23 mm/핀10 mm가 함께 있어 23 mm가 어느 조립 기준인지 불명확하다. dimensioned drawing 없이 25 mm PCB 간격에 맞는다고 결론내리지 않는다.
- 결론: **25 mm 실제 결합 간격을 입증한 부품/조합 미확정**. 긴 핀 전체 길이와 실제 PCB 사이 거리 또는 contact engagement는 다르다. 이 항목은 제조 잠금 해제 전 필수 검증 사항이다.

## 남아 있는 제작 승인 조건

1. 선택된 amp 모듈의 기구 실측과 SD/GAIN 회로 확인 또는 문서화된 정품 모듈로 변경 승인.
2. 25 mm GPIO 실제 mating stack 검증.
3. 12 mm LCD 높이에서 실제 수핀 삽입깊이·기계적 간섭 검증.
4. 직각 센서 소켓의 도면 기준 위치·높이와 정확 판매 센서 PCB 치수 검증.
5. 정확 스위치 제조사/모델 확정 후 해당 원본 도면대로 footprint 적용.

사이트의 재고 표시와 실물 확보는 다르다. 위 소싱 결과는 구매·조립·제작 완료가 아니며, 확인되지 않은 치수를 임의 CAD로 메우지 않는다.
