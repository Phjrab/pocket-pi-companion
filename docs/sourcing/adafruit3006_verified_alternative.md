# Adafruit #3006 문서화 대안 검증

확인:2026-10-21 10:55 UTC. 업데이트11:08 UTC: 사용자가 Adafruit #3006를 명시 선택해 설계 채택은 확정되었다. 새 제공 DeviceMart no15895948의 품목 일치와 재고는 조회503으로 미검증이며 `DEVICEMART_15895948_VERIFICATION.md` 참조. 원본 mono Eagle 파일의 좌표와 배선을 직접 읽었다.

## 출처와 구매 후보

- 국내몰: https://m.robotscience.kr/goods/view?no=9825 , RS-009825. 사이트 캐시 국내재고16개,14,300원 VAT 포함. 현재 실시간 수량 미확인. 수량 표시와 확보/예약은 다르다.
- 제조사: https://www.adafruit.com/product/3006
- 회로/기구 공식: https://learn.adafruit.com/adafruit-max98357-i2s-class-d-mono-amp/downloads
- Eagle: https://github.com/adafruit/Adafruit-MAX98357-I2S-Amp-Breakout
- Mono STEP: https://github.com/adafruit/Adafruit_CAD_Parts/tree/main/3006%20MAX98357
- 원본 파일: `source_documents/adafruit3006/Adafruit MAX98357 Breakout.brd`, `.sch`, `license.txt`, `README.md`. Designed by Limor Fried/Ladyada for Adafruit Industries, CC BY-SA; 원본 라이선스와 README를 함께 보존한다.

## 원본 Eagle 기구 좌표

원점은 외곽 envelope 좌하단, x오른쪽/y위, 부품면 view. 모든 길이는 mm.

- PCB envelope x0..17.78, y0..19.05; 모서리 반경2.54.
- JP1 header y2.54,2.54 pitch, pad drill1.0/diameter1.9304.
- JP1 pad1 VIN/VDD (16.51,2.54), pad2 GND(13.97,2.54), pad3 SD_MODE(11.43,2.54), pad4 GAIN(8.89,2.54), pad5 DIN(6.35,2.54), pad6 BCLK(3.81,2.54), pad7 LRCLK(1.27,2.54).
- 장착홀(2.54,16.51),(15.24,16.51), drill2.5/pad3.2; hole pitch12.70.
- 제품 prose의19.4×17.8 mm와 Eagle의19.05×17.78 mm는 정확히 같지 않다. 제조용 geometry는 원본 CAD와 입고 실물 revision 대조로 확정해야 한다.
- 터미널 블록은2024-06-13부터 pre-soldered 출하라고 제조사가 명시한다. 제품페이지 높이3.0 mm를 단자 포함 총높이로 받아들이면 안 된다. 터미널 생략을 전제로 한 공간 설계와 자동 호환되지 않는다.

## 회로 검증

- U1 MAX98357A. VDD는 JP1-1과 IC 전원으로 연결.
- SD_MODE는 JP1-3, IC pin4, R1 한쪽에 연결. R1은1 MΩ이며 다른 쪽은VDD. 즉 기본 mono 설정의 divider 경로가 명확하다.
- GAIN은 JP1-4와 IC pin2만 연결: open/floating 기본9 dB.
- DIN=JP1-5, BCLK=JP1-6, LRCLK=JP1-7.
- 스피커 출력은 별도 bridge +/−이며 GND로 연결하면 안 된다.
- MAX98357A 데이터시트상 5 V 공급/3.3 V I2S 논리/무MCLK가 적합하다. 실제 Pi5 소프트웨어와 핀mux는 시스템 검증 범위다.

## OpenIdea 및 현 J6 대비

VIN에서 시작하는7핀 순서는 기존 J6와 일치한다. OpenIdea 사진도 동일한 논리 순서지만, 사진만으로 같은 기판 치수·핀offset·장착홀을 확정할 수 없다. Adafruit #3006를 선택하면 정확 원본 geometry로 footprint, keepout,terminal 높이를 갱신하고 실물 revision을 대조한다. OpenIdea를 선택하면 이 원본 CAD를 복사하는 것이 아니라 별도로 기구·배선 실측해야 한다.
