# DeviceMart 국내 조달 조사

상품 재고·가격 확인: 2026-10-21 08:01–08:19 UTC (17:01–17:19 KST). 요구사항/기술자료 갱신: 같은 날 09:22 UTC (18:22 KST). 주문·장바구니 추가·판매자 문의는 하지 않았다.

## 결론

**국내 재고 조건으로 전체 BOM을 확정하지 못했다. 이 문서는 구매 후보/제외 근거이며 제작 승인 BOM이 아니다.** 기존 DFR0664/Adafruit 기반 설계를 새 부품에 그대로 적용하면 안 된다. 특히 앰프, GPIO 적층 커넥터, 일부 수동소자와 모듈의 정확한 기구 치수가 미확정이다.

국내 후보는 공개 상품검색 응답의 `isforeign=N`, `goods_status=normal`, `provider_name=본사`, 양수 `stock`를 상품 페이지와 교차검증했다. 이 값은 판매사이트의 공개 카탈로그 수량이며 실제 창고 실사 또는 예약 보장은 아니다. 화면에 숫자를 표시하지 않는 품목은 “검색 카탈로그 수량”이라고 구분한다. `stock=0`와 무제한 주문 설정이 함께 있는 품목은 주문가능 표시만으로 재고 보유라고 판정하지 않았다. 준비기간은 출고 확약이 아니다.

## LCD는 사용자 보유품 사용

최신 지시에 따라 LCD 구매는 제외한다. 사용자 보유 2.4인치 TFT 터치 모듈을 별도로 식별 중이며, 아래 조달 부품과 연결하기 전에 실제 컨트롤러·핀아웃·전압·기구 치수를 검증해야 한다. SEENGREAT 및 DFR0664 조사 자료는 대체품 조사 기록일 뿐 구매/실장 대상으로 선택된 것이 아니다.

## 주요 기능 후보

가격은 원화, VAT 포함, 배송비 별도다. 제품명에 링크한 URL이 정확한 판매 품목이다.

| 기능 | 정확한 후보 / DeviceMart 번호 | VAT 포함 | 재고 근거 | 준비기간 | 설계 제약 |
|---|---|---:|---|---|---|
| 기울기 | [JK전자 ADXL345 / 38318](https://www.devicemart.co.kr/goods/view?no=38318) | 18,700 | 상품 구매가능수량 및 공개 카탈로그 812, 국내분류·정상 | 2–3일 | 3축 가속도이며 자이로가 아니다. 2.0–3.6V. 정확한 외곽/홀좌표 미확인 |
| 조도 우선 | [Voltly BH1750 GY-30 VLT-LCM011 / 15960467](https://www.devicemart.co.kr/goods/view?no=15960467) | 2,640 | 공개 카탈로그 89, 국내분류·정상. 상품 화면 수량 미표시 | 3–4일 | 32.6×15.1mm. 3–5V, Pi에서는 3.3V 공급. 정확한 홀좌표 미확인 |
| 조도 소형 대안 | [Voltly BH1750 GY-302 VLT-LCM009 / 15960235](https://www.devicemart.co.kr/goods/view?no=15960235) | 3,190 | 공개 카탈로그 98, 국내분류·정상. 상품 화면 수량 미표시 | 3–4일 | 13.9×18.5mm. 정확한 헤더/홀좌표 미확인 |
| I2S 마이크 | [Voltly SPH0645 VLT-AMP026 / 15961285](https://www.devicemart.co.kr/goods/view?no=15961285) | 14,960 | 공개 카탈로그 98, 국내분류·정상. 상품 화면 수량 미표시 | 3–4일 | 3.3V. 해당 사진 핀순서 확인, Adafruit3421과 동일 풋프린트라고 가정 금지 |
| 스피커 | [Voltly 40mm 4Ω 3W VLT-SK003 / 15960339](https://www.devicemart.co.kr/goods/view?no=15960339) | 2,310 | 공개 카탈로그 78, 국내분류·정상 | 3–4일 | 케이스 고정 및 앰프 출력 정격 확인 필요 |
| I2S 앰프 | 확정 품목 없음 | — | 아래 제외/보류 표 참고 | — | 이 항목 때문에 전체 국내 BOM 확정 불가 |

위 기능 후보는 어느 것도 현재 PCB의 제조용 풋프린트 승인까지 의미하지 않는다. 구체적 핀순서, 사진, 상세 URL은 [센서 조사](domestic_sensors.md)와 [LCD/오디오 조사](domestic_lcd_audio.md)에 있다.

## 수동소자·커넥터 조사

아래는 기존 REV A 요구 수량이다. 새 부품/회로 선택 후 수량과 풋프린트를 재확인해야 한다.

| 기능/수량 | 정확한 판매 후보 | VAT 포함 가격 | 국내/재고 판정 | 적용 여부 |
|---|---|---:|---|---|
| 0805 10kΩ ×4 | [TA-I 2012 J급 10kΩ / 19263](https://www.devicemart.co.kr/goods/view?no=19263) | 5.5/개, 100개 단위 550 | 국내분류·정상, 수량 미확인 | ±5%, 범용 규격 배송. 정확 MPN 미고정. 재고 미확정 |
| 0805 1kΩ ×3 | [TA-I 2012 J급 1kΩ / 19277](https://www.devicemart.co.kr/goods/view?no=19277) | 5.5/개, 100개 단위 550 | 국내분류·정상, 수량 미확인 | ±5%, 범용 규격 배송. 정확 MPN 미고정. 재고 미확정 |
| 0805 100nF ×4 | [WALSIN 2012 100nF K급 50V / 8191](https://www.devicemart.co.kr/goods/view?no=8191) | 44/개, 100개 단위 4,400 | 국내분류·정상, 수량 미확인 | 용량/전압/±10% 확인. 정확 MPN·유전체 미고정 |
| 47µF 벌크 ×1 | [SMD E/C 16V 47µF 105°C 6.3×5mm / 1245624](https://www.devicemart.co.kr/goods/view?no=1245624) | 99 | 공개 카탈로그 328, 국내분류·정상 | 원래 1206 MLCC와 다름. 극성 및 풋프린트 변경 필요 |
| 47µF 1206 원안 | [Samsung CL31A476MPHNNNE / 12545848](https://www.devicemart.co.kr/goods/view?no=12545848) | 165,000/릴 | 국내분류·정상, 카탈로그 98. 준비1주일 | 10V 47µF X5R, 2,000개 릴. 소량 BOM에 부적합. 출고/국내 보유 재확인 필요 |
| PTC ×1 원안에 가까움 | [FUZETEC FSMD110-16-1812 / 27750](https://www.devicemart.co.kr/goods/view?no=27750) | 99 | 국내분류·정상, 수량 미확인 | 1.1A hold/16V, 원래1A에서 변경. 상세 규격 확인 후만 승인 |
| PTC 양수수량 대안 | [FUZETEC FSMD110-16-1210R / 12198255](https://www.devicemart.co.kr/goods/view?no=12198255) | 132 | 공개 카탈로그 700, 국내분류·정상 | 1210으로 풋프린트 변경. 1.1A hold/16V. 최소판매단위 확인 필요 |
| 다이오드 ×1 | [SS14 / 11911](https://www.devicemart.co.kr/goods/view?no=11911) | 55 | 국내분류·정상, 수량 미확인 | 실제 상세는 DO-214AC/SMA, MOQ10. BAT54W/SOD123와 다른 풋프린트. 저전류 Vf/동작 검증 필요 |
| 버튼 ×3 | [ITS-1105-4.3mm / 2213](https://www.devicemart.co.kr/goods/view?no=2213) | 44 | 국내분류·정상. 카탈로그 수량 9,863,727은 대량 기본값 가능성 있어 실재고 수치로 인용 안 함 | 판매 도면 확인: 6×6mm, 높이4.3mm, 6.5×4.5mm 홀간격, Ø1mm. 단자1–2 및3–4가 각각 같은 접점 |
| 녹색 0805 LED ×1 | [LS-SP170YG34-5 / 2745](https://www.devicemart.co.kr/goods/view?no=2745) | 77/개, 10개 단위 770 | 국내분류·정상, 수량 미확인 | 정확 극성/휘도/전압 데이터 확인 필요 |
| 40핀 2.54mm female ×1 | [CONNFLY straight 2×20 / 2828](https://www.devicemart.co.kr/goods/view?no=2828) | 440 | 국내분류·정상, 수량 미확인 | **16mm 적층 높이 조건을 충족한다고 확인되지 않음** |
| 40핀 right-angle 대안 | [CONNFLY 2×20 right-angle / 39195](https://www.devicemart.co.kr/goods/view?no=39195) | 781 | 공개 카탈로그 1,862, 국내분류·정상 | 직각형이라 원안 적층 커넥터 대체 아님 |
| 1×6 socket | [CONNFLY 1×6 2.54mm / 12136](https://www.devicemart.co.kr/goods/view?no=12136) | 121 | 국내분류·정상, 수량 미확인, 준비1–2일 | 모듈 변경 후 필요 수량 재결정 |
| 1×5 socket | [CONNFLY 1×5 2.54mm / 12494](https://www.devicemart.co.kr/goods/view?no=12494) | 110 | 주문가능, 준비3–4일. 국내 실재고 미확인 | 모듈 변경 후 필요 수량 재결정 |
| 1×7 socket | [CONNFLY 1×7 2.54mm / 12495](https://www.devicemart.co.kr/goods/view?no=12495) | 121 | 주문가능, 준비3–4일. 국내 실재고 미확인 | 앰프 변경 후 필요 여부 재결정 |
| 1×10 socket | [CONNFLY 1×10 2.54mm / 3586](https://www.devicemart.co.kr/goods/view?no=3586) | 143 | 주문가능, 준비1–2일. 국내 실재고 미확인 | LCD 변경 후 필요 여부 재결정 |
| 보조 GPIO 케이블 | [NT-IDC DIP PLUG 40P 70mm / 1322186](https://www.devicemart.co.kr/goods/view?no=1322186) | 2,970 | 공개 카탈로그57, 국내분류·정상 | 케이블 캐리어 대안일 뿐 direct-stack HAT 대체로 승인 안 됨 |
| LCD 스페이서/나사 | 미확정 | — | 사용자 보유 LCD 외곽/홀/높이 확인 전 규격 확정 불가 | 기존 DFR0664용18mm 규격을 적용 금지 |
| Pi M2.5 스페이서 | 미확정 | — | 적층 커넥터 높이 미확정 | 냉각기/포트 간섭 검증 후 선정 |
| 터치 | REV A 미실장 확장 기능 | — | 부품 구매 목록에서 제외 | 3.3V/OUT/GND 헤더만 선택 사항. 터치 센서 장착 완료로 표현 금지 |

## 해외 또는 상태 불명으로 제외/보류

| 항목 | 정확한 링크 | 제외 또는 보류 이유 |
|---|---|---|
| 원안 LCD DFR0664 | [16057339](https://www.devicemart.co.kr/goods/view?no=16057339) | [해외]1주일 |
| LIS3DH Adafruit2809 | [12496230](https://www.devicemart.co.kr/goods/view?no=12496230) | [해외]2주일. QT 리비전/레거시 핀아웃 차이도 존재 |
| VEML7700 Adafruit4162 | [10916389](https://www.devicemart.co.kr/goods/view?no=10916389) | [해외]2주일. QT 리비전의 외곽 변경 |
| MAX98357 Adafruit3006 | [12496231](https://www.devicemart.co.kr/goods/view?no=12496231) | [해외]2주일 |
| MAX98357 SparkFun DEV-14809 | [10824349](https://www.devicemart.co.kr/goods/view?no=10824349) | 품절/재고확보중 |
| MAX98357 DFR0954 | [14624344](https://www.devicemart.co.kr/goods/view?no=14624344) | 현재 재고확보중. 검색 stock21만 보고 판매가능이라 판정 금지 |
| MAX98357 M5 U055-B | [15775759](https://www.devicemart.co.kr/goods/view?no=15775759) | 카탈로그 국내분류/46/정상이지만 상품별 해외·주문제작 특이사항과 충돌. 전원 설명도 공식 schematic과 충돌. 국내조달 및 정확 리비전 확정 필요 |
| PCM5102APWR bare IC | [15155099](https://www.devicemart.co.kr/goods/view?no=15155099) | 직접 조회 [해외]2주일, 재고1,730은 해외 수량. VAT2,992원. 국내 조건 제외 |
| PCM5102A THC-AS02 | [15366652](https://www.devicemart.co.kr/goods/view?no=15366652) | 해외분류, 준비1주일 |
| UDA1334 Adafruit3678 | [1376567](https://www.devicemart.co.kr/goods/view?no=1376567) | 해외분류, 준비2주일 |
| Adafruit1979 stacking GPIO | [15820236](https://www.devicemart.co.kr/goods/view?no=15820236) | [해외]2주일. Digi-Key 유통 대안14263225도 국내재고 아님 |
| OMRON B3F-1000 국내 수입품 | [12765200](https://www.devicemart.co.kr/goods/view?no=12765200) | 납기미정·재고확보중 |
| OMRON B3F-1000 Digi-Key | [8920712](https://www.devicemart.co.kr/goods/view?no=8920712) | 해외 유통사 재고. 구매가능 수량이 있어도 국내재고 아님 |
| Adafruit1374 touch | [1314255](https://www.devicemart.co.kr/goods/view?no=1314255) | [해외]2주일. 선택 확장 기능이므로 이번 실장 목록 제외 |

## 오디오 경로 재설계 대안

[CS4344-CZZ / 1058332](https://www.devicemart.co.kr/goods/view?no=1058332)는 공개 카탈로그 국내분류·정상·수량592, VAT1,430원, 준비1–2일이며 상품별 해외 안내는 확인되지 않았다. 그러나 단종 bare DAC이며 MCLK를 요구한다. 국내 [PAM8403 VLT-AMP018 / 15959736](https://www.devicemart.co.kr/goods/view?no=15959736), 공개 카탈로그82개/VAT990원, 와 조합하려면 DAC 클록·전원·필터·아날로그 앰프와 별도 PCB 설계/검증이 필요하다. 기존 MAX98357 I2S 헤더에 직접 대체할 수 없다. [Cirrus 공식 제품 자료](https://www.cirrus.com/products/cs4344-45-48) 참고. 이 대안 역시 실장 확정 BOM에는 포함하지 않는다.

## USB 오디오: 최신 사용자 지시로 제외한 과거 조사

**2026-10-21 09:21 UTC 갱신: 사용자가 스피커는 GPIO 연결을 원한다고 명시했으므로 USB 사운드카드는 제외한다. 아래는 과거 조사 기록이며 현재 제안/구매/실장 대상이 아니다.** 전원 USB-C와 오디오 USB 사용은 별개의 요구이며 USB-C 전원 요청을 USB 사운드카드 허용으로 해석하지 않는다. 공식 Active Cooler 간섭 검증도 별도로 필요하다.

| 우선순위 | 제품 | 판매/재고 근거 | VAT 포함 가격·준비기간 | 제조사 상세 사양과 제약 |
|---|---|---|---|---|
| 제외: 과거 조사 | [Coms BT863 / 12508256](https://www.devicemart.co.kr/goods/view?no=12508256) | 공개 카탈로그 국내분류·정상·수량82, 상품 화면은 수량 미표시 | 14,080원, 2–3일 | USB Audio Class 1.0, Linux 지원 명시. USB-A, 3.5mm 스테레오 출력/모노 마이크 입력. 외형26×52×10mm. Pi5/Raspberry Pi OS 실기는 미검증 |
| 제외: 과거 조사 | [Coms BT495 / 10892150](https://www.devicemart.co.kr/goods/view?no=10892150) | 공개 카탈로그 국내분류·정상·수량90 및 상품 화면 구매가능수량90개 | 4,510원, 1주일 | 마이크 입력/이어폰 출력, USB Audio/HID Class 1.1이라고 판매 상세에 표기. 57×25×13mm. 제조사 운영체제 목록에 Linux 미기재이므로 별도 검증 필요 |

제조사 자료: [BT863 상세 이미지](https://comsmart.co.kr/productnew/sub19/BT863.jpg), [BT495 상세 이미지](https://comsmart.co.kr/productnew/sub19/BT495.jpg). 상세 이미지와 상품 페이지 텍스트를 `source_documents`에 보존했다. BT863의 “9.1”, BT495의 “7.1” 표기는 가상 음향 기능 광고이며 물리 출력 채널 수로 해석하지 않는다.

폐기한 USB 대안의 연결 개념은 Pi5 USB → BT863 스테레오 출력 한 채널 → 국내 PAM8403 VLT-AMP018 → 4Ω 3W 스피커다. 기존 I2S 마이크는 별도 유지할 수 있다. 스테레오 L/R을 서로 직접 단락하거나 PAM8403의 BTL 스피커 출력을 GND에 연결하면 안 된다. 케이블/오디오 입력 단자, 입력 레벨과 볼륨, 전원 잡음, 한 채널 사용 또는 적절한 모노 합성, 전체 케이스 배치는 추가 검증 조건이다. 현재 문서는 이 경로의 제조용 회로를 승인하지 않는다.

추가 확인 후 비추천한 [FunnyKIT USB AUDIO CODEC F005 / 13220](https://www.devicemart.co.kr/goods/view?no=13220)는 PCM2902 기반 키트로, 국내분류·정상·카탈로그64개, VAT35,640원, 준비2–3일이다. PCB65×70mm로 소형 HAT 통합에 불리하고, 광통신 커넥터 2개가 포함되지 않는다고 명시되어 우선안에서 제외했다.

## GPIO 오디오 재검토: MCLK 조건

2026-10-21 09:22 UTC 확인한 [Raspberry Pi 공식 I2S 백서, Release 1, 2026](https://pip-assets.raspberrypi.com/categories/1259-audio-camera-and-display/documents/RP-009699-WP-1-Using%20the%20I2S%20peripherals%20on%20Raspberry%20Pi%20SBCs.pdf)의 p4는 MCLK 출력을 Raspberry Pi SBC의 지원 기능으로 두지 않는다. GPIO18 BCLK / GPIO19 LRCLK / GPIO21 DOUT 경로는 MCLK가 필요 없는 DAC/앰프에 적합하며, CS4344에 필요한 MCLK를 자동으로 제공한다고 가정해서는 안 된다. CS4344 대안에는 동기 클록 회로 및 소프트웨어 검증이 추가로 필요하다. 재고가 있다는 사실만으로 기존 MAX98357 회로를 대체할 수는 없다.

## Bare I2S 앰프 한정 재확인 결과

2026-10-21 09:21–09:23 UTC, USB 제외 지시 후 기존 실패한 모듈 탐색을 반복하지 않고 bare IC 후보 MAX98357 / MAX98360 / TAS5760 / SSM2518을 정확 검색했다. 기존 MAX98357/MAX98357A 저장 공개 카탈로그에는 모듈/HAT만 있고 bare IC는 없었다. 신규 정확 검색은 DeviceMart 상품검색 페이지에서 HTTP503이 발생하여 현재 재고 응답을 얻지 못했다. 검색엔진 색인에서도 검증 가능한 해당 DeviceMart 상품 페이지를 찾지 못했다. 이는 칩이 없다는 단정이 아니라 **국내 재고·호환성이 확인된 출력 부품을 아직 확보하지 못한 상태**다. 조회는 읽기 전용이며 접근 거부가 아니라 사이트 응답 오류였다.

확인 시도 URL: [MAX98357](https://www.devicemart.co.kr/goods/search?search_text=MAX98357), [MAX98360](https://www.devicemart.co.kr/goods/search?search_text=MAX98360), [TAS5760](https://www.devicemart.co.kr/goods/search?search_text=TAS5760), [SSM2518](https://www.devicemart.co.kr/goods/search?search_text=SSM2518).

현실적인 중간 설계는 GPIO18/BCLK, GPIO19/LRCLK, GPIO21/DOUT와 적절한 전원/GND의 앰프 확장 인터페이스를 예약하는 것이다. 그러나 부품 및 핀아웃/전압/소프트웨어가 미확정인 인터페이스만으로 스피커 기능 구현 또는 제작 완성을 주장할 수 없다. 최종 앰프 확인 전 출력 부품은 미실장·미검증, 제조 승인 보류로 표시해야 한다. USB-C는 Pi 전원 입력으로 유지하고 USB 오디오로 대체하지 않는다.

## 공식 기술자료

- [ADXL345 IC 공식 데이터시트](https://www.analog.com/media/en/technical-documentation/data-sheets/adxl345.pdf). IC의 전압/통신 규격만 검증하며 JK전자 모듈의 기구 치수를 대신하지 않는다.
- [ITS-1105 해당 판매 도면](https://www.devicemart.co.kr/data/collect_img/kind_0/goods/detail/4910_imgl5.jpg).
- [SS14 해당 판매 상세](https://www.devicemart.co.kr/goods/view_contents?no=11911&setMode=pc&zoom=1). SMA 패키지 명시.

- [SEENGREAT 220733 LCD 문서/핀아웃](https://seengreat.com/wiki/67/1-3-inch-lcd-display).
- [M5Stack U055-B 문서](https://docs.m5stack.com/en/hat/Hat_SPK2), [공식 회로](https://m5stack-doc.oss-cn-shenzhen.aliyuncs.com/580/Sch_Hat_SPK2.pdf). 웹 문서 전원4.5–5.5V와 회로 P1 pin7 3.3V의 차이를 해결하지 않고 Pi5V에 연결하지 말 것.
- 기존 LCD만 해당: [DFRobot DFR0664](https://wiki.dfrobot.com/dfr0664), [회로](https://dfimg.dfrobot.com/wiki/21137/DFR0664_st7789-240-320-ips-lcd-display-module_schematics_v1.pdf), [외곽도](https://dfimg.dfrobot.com/wiki/21137/DFR0664_st7789-240-320-ips-lcd-display-module_dimension_v1.pdf). 국내 조건으로 제외했으므로 이 자료가 새 LCD 치수 근거가 되지 않는다.
- 기존 Adafruit만 해당: [3421 microphone](https://www.adafruit.com/product/3421), [3006 amplifier](https://www.adafruit.com/product/3006), [2809 LIS3DH](https://www.adafruit.com/product/2809), [4162 VEML7700](https://www.adafruit.com/product/4162). 다른 판매자 모듈에 동일 풋프린트를 자동 적용하지 않는다.

## 남은 승인 조건

1. 국내 재고가 확인된 오디오 출력 경로를 확정한다. 해외 예외 구매나 다른 판매처는 승인되지 않았다.
2. 16mm 보드 간격과 실제 GPIO 접촉 길이를 충족하는 국내 커넥터를 확정한다.
3. 새 LCD·센서·마이크의 정확한 header pitch/홀좌표/높이와 광센서·마이크 노출을 검증한다.
4. PCB BOM, 심벌 핀번호, 풋프린트, 배선, 테스트 및 Gerber를 함께 갱신한다. 이 조사표만 바꾼 채 기존 제작파일을 주문하지 않는다.
