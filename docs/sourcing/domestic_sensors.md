# 국내 재고 센서 조사 (2026-10-21 08:06 UTC)

## 판정 기준
DeviceMart 공개 검색 카탈로그의 isforeign=N, stock>0, 판매정상, 본사 공급표시를 교차검증했다. 구매 버튼이나 준비기간만으로 재고 판정하지 않았다. 표시 수량은 판매처 데이터이며 실사/예약 보장은 아니다. 주문/장바구니/문의는 하지 않았다.

## 우선 후보

### 기울기: JK전자 ADXL345 3축 가속도 센서 모듈
- 상품번호 38318; https://www.devicemart.co.kr/goods/view?no=38318
- 17,000원 VAT 별도, 18,700원 포함. 준비 2~3일.
- 현재 공개 상품HTML의 구매가능수량 812개. 카탈로그도 stock=812, isforeign=N, goods_status=normal, provider_name=본사.
- 검색엔진 캐시는 816개로 오래되어 사용하지 않는다.
- 정확한 해당 상품 상세: https://www.devicemart.co.kr/goods/view_contents?no=38318&setMode=pc&zoom=1
- 전원 2.0~3.6V, I2C/SPI. Pi 3.3V 사용에 적합한 전원범위.
- 실제 판매사진에서 핀 순서 GND, VCC, CS, INT1, INT2, SDO, SDA, SCL 확인. https://www.devicemart.co.kr/data/collect_img/kind_0/goods/large/38318.jpg
- 기구 치수 및 홀간격 미확인. 상품 링크의 제조사 매뉴얼은 작업중이라고만 표시한다. 검색에 나오는 JK GY-80 매뉴얼은 다른 보드이므로 치수를 가져오면 안 된다. PCB 풋프린트 확정 금지.

### 조도: Voltly BH1750FVI GY-30 [VLT-LCM011]
- 상품번호 15960467; https://www.devicemart.co.kr/goods/view?no=15960467
- 2,400원 VAT 별도, 2,640원 포함. 준비 3~4일.
- 공개 검색 카탈로그 stock=89, isforeign=N, goods_status=normal, provider_name=본사. 상품페이지는 수량을 노출하지 않는다. 따라서 사용자에게는 “공개 카탈로그 재고89개”로 정확히 표현할 것.
- 정확한 상품 상세: https://www.devicemart.co.kr/goods/view_contents?no=15960467&setMode=pc&zoom=1
- I2C, 공급 3~5V, 외곽32.6x15.1mm. 주소 ADDR open 0x23, High 0x5C. 16-bit, 0~65535lux.
- 정확한 핀 피치/홀간격 미확인. 해당품 사진 대조 및 실측 전 PCB 제조용 풋프린트 확정 금지.

### 더 작은 조도 대안: Voltly BH1750 GY-302 [VLT-LCM009]
- 상품번호15960235; https://www.devicemart.co.kr/goods/view?no=15960235
- 2,900원 VAT 별도, 3,190원 포함. 준비3~4일.
- 공개 카탈로그 stock98, isforeign=N, normal, 본사. 상품페이지 수량 미노출.
- 정확한 상품 상세: https://www.devicemart.co.kr/goods/view_contents?no=15960235&setMode=pc&zoom=1
- 3~5V, 외곽13.9x18.5mm, 16-bit, 0~65535lux. 해당 상세 텍스트는 핀순서/피치/I2C주소 미기재. 일반 GY302 풋프린트를 임의로 확정하지 말 것.

## 추가 후보 및 제외
- 디지털 ADXL345 TS0243, 상품1382251, https://www.devicemart.co.kr/goods/view?no=1382251 : 공개 카탈로그 stock843/isforeignN/본사/normal, VAT9900원. 상세에는 정밀치수 없음.
- WK ADXL345 WK-ADB-K07-25, 상품13962187, https://www.devicemart.co.kr/goods/view?no=13962187 : 카탈로그 stock192/isforeignN/본사/normal, VAT9570원. 기구정보 추가확인 필요.
- DFRobot BH1750 SEN0097, 상품1066913, https://www.devicemart.co.kr/goods/view?no=1066913 : 상품 공개 구매가능46개, 준비4~5일, VAT8910원. isforeign=null로 국내확정 후보에서는 보류. 해당 상세는21x16x3.3mm, I2C, 3~5V를 명시.
- SZH BH1750 GY302 EK070, 상품1289977: 준비2~3일, VAT2750원, isforeignN이나 stock0/수량미공개라 현재재고 확정 제외.
- SZH MPU6050 GY521 EK007, 상품1247052: 준비2~3일, VAT4950원, 보유재고소진시 약1주추가 문구 있으나 현재수량미공개. 제외.
- VEML7700 SZH-MIN064 상품15916721, DFRobot SEN0228 상품1358406, Adafruit4162 상품10916389, Adafruit BH1750 4681 상품12789599: 해외 준비 표기로 제외.

## 증거 보관
공개 카탈로그 JSON: source_documents/catalog_ADXL345.json, source_documents/catalog_BH1750.json. 원본 공개 상품HTML 및 상세HTML/사진: source_documents/domestic_sensors/. 검색은 공개 검색화면이 호출하는 /goods/search_sphinx_ajax만 사용했다.

GY-30 해당 상품 상세 사진 실독 결과: 단자열 한쪽부터 GND, ADD, SDA, SCL, VCC 순서. 사진 출처 http://smarfocus.hgodo.com/gd5replace/smartfocus/data/editor/goods/220809/EM-SBI-016_154735.jpg . 이미지의 GND쪽 패드는 원형, VCC쪽 패드는 사각형으로 보인다. 실물 방향 대조 필수.

## SPH0645 마이크 추가 검증 (2026-10-21 08:09 UTC)
- Voltly SPH0645 I2S MEMS 마이크 센서 VLT-AMP026, 상품15961285.
- 상품: https://www.devicemart.co.kr/goods/view?no=15961285
- 정확 상세: https://www.devicemart.co.kr/goods/view_contents?no=15961285&setMode=pc&zoom=1
- 상세는 상품명 및 사진만 제공한다. 수치 치수, 헤더피치, 홀간격, 홀직경은 명시하지 않는다. 따라서 Adafruit3421 복제품처럼 보여도 그 풋프린트를 그대로 제조용으로 확정할 수 없다.
- 사진의 음공/신호라벨 면을 위로 보고 장착홀2개를 위쪽, 헤더6개를 아래쪽에 두면 왼쪽부터 SEL, LRCL, DOUT, BCLK, GND, 3V. 반대 실장부품면으로 보면 순서가 반전된다.
- 사진 자체는 VIN/logic 3.3V 표기. 정확 전압한계/풀업구성/회로도 미제공.
- 해당 상세 사진: http://smartfocus.godohosting.com/gd5replace/smartfocus/data/editor/goods/230623/DETAIL-EM-MA-125-01_131453.jpg
- 원본 저장: source_documents/domestic_sensors/sph_detail.jpg 및 sph_detail.html.
- 국내구분N/stock98/normal은 부모 조사에서 전달받은 값이며 이 추가 검증에서는 재고 API를 반복조회하지 않았다.

## REV C GY-302 물리 핀순서 추가 검증 (2026-10-21 09:29 UTC)

DeviceMart15960235의 저장 상세HTML에서 연결된 실제 판매사진을 내려받아 판독했다.
- 실크/비부품면: 헤더 열을 왼쪽, 큰 장착홀2개를 오른쪽으로 두면 위→아래 **VCC, GND, SCL, SDA, ADDR**.
- 반대 부품면: 장착홀2개를 위, 헤더를 아래로 두면 좌→우 **ADDR, SDA, SCL, GND, VCC**. 뒤집을 때 순서가 반전되는 점 주의.
- 원본 실크면+자 사진: http://smarfocus.hgodo.com/gd5replace/smartfocus/data/editor/goods/220809/EM-SBI-014-3_154405.jpg
- 원본 부품면: http://smarfocus.hgodo.com/gd5replace/smartfocus/data/editor/goods/220809/EM-SBI-014-2_154405.jpg
- 저장: `source_documents/domestic_sensors/vlt302_3.jpg` 및 `vlt302_2.jpg`.
- 명시 외곽은13.9×18.5mm. 판매 상세에 정확2.54mm 헤더피치, 홀XY, 홀직경은 수치 명시되지 않았다. 자와 함께 찍힌 사진에서 약2.5mm로 보이는 것은 관찰일 뿐 제작 승인 치수가 아니다.
- 직접 소켓 사용 시 위 순서로 심벌을 검토할 수 있으나, 실물/정식 도면 확인 전 기구 풋프린트 제조 보류는 유지한다.
