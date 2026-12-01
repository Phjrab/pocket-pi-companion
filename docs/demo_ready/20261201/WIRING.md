# Pocket Pi 시연 배선과 센서

2026-12-01 KST. 아래 배선은 [통합 실행 문서](../../desk_mate_integration/RUNBOOK.md)의 브레드보드 프로필 예시를 [프로필 코드](../../../software/pocket_pi/web/hardware/profile.py)로 해석한 결과다. 표는 초기 Y축 전용 프로필 기준이다. 같은 날 Pi 5에 접속해 실행 프로필에서 CH2를 VRx로 활성화하고 두 축의 움직임을 확인했다. 현재 프로필에서 CH3–CH7은 미배정이다. [Pi 5 실측과 현재 배선](PI5_LIVE.md)

## 문서상 기준 프로필

```json
{"adc":true,"question_button":true,"joystick_button":true,"dht11":true,"keypad":true,"buzzer":{"pins":[12,13,19]},"led":true,"oled":true}
```

| 장치 또는 신호 | BCM | 40핀 헤더 물리 번호 | 프로필과 연결 점검 |
| --- | --- | --- | --- |
| OLED SDA / SCL | 2 / 3 | 3 / 5 | I²C1, 7비트 주소 `0x3C`, SDA/SCL 풀업 3.3 V |
| MCP3008 MOSI / MISO | 10 / 9 | 19 / 21 | SPI0, Pi와 ADC의 신호 레벨 및 공통 GND 확인 |
| MCP3008 SCLK / CE0 | 11 / 8 | 23 / 24 | SPI0 CS0, 기본 장치 `/dev/spidev0.0` |
| 문제 버튼 | 5 | 29 | 내부 풀업 입력, 누를 때 GND |
| 조이스틱 SW | 27 | 13 | 내부 풀업 입력, 누를 때 GND |
| DHT11 데이터 | 17 | 11 | 모듈 DATA 풀업 전압 확인 |
| 키패드 행 R1~R4 | 6 / 16 / 20 / 21 | 31 / 36 / 38 / 40 | 실제 커넥터 행 순서 확인 |
| 키패드 열 C1~C4 | 22 / 26 / 18 / 25 | 15 / 37 / 12 / 22 | 실제 커넥터 열 순서 확인 |
| 트리오 부저 | 12 / 13 / 19 | 32 / 33 / 35 | 단일 프로필 `"buzzer": true`는 BCM12 |
| LED | 14 | 8 | UART TX 대체 기능 확인 |
| C920 영상·마이크 | — | — | USB, 영상과 ALSA 캡처 장치 확인 |
| 화면과 현재 오디오 출력 경로 | — | — | HDMI |

| MCP3008 입력 | 문서상 용도 | 확인할 사항 |
| --- | --- | --- |
| CH0 | LDR | 원시 범위 0–1023, 가리고 밝힐 때 값의 방향 확인 |
| CH1 | 조이스틱 VRy | 중립 원시값과 위·아래 방향 확인 |
| CH2 | 미배정 | VRx 후보, 실제 연결 후에만 `x_channel: 2` |
| CH3–CH7 | 미배정 | 새 입력을 추가할 때 실제 사용 여부 확인 |

일반 BCM 2–27 중 총 21개가 배정된다. 남은 후보는 BCM23(물리 16), BCM24(18), BCM4(7, 1-Wire 확인), BCM7(26, SPI0 CE1 확인), BCM15(10, UART RX 확인)이다. GPIO0/1(물리 27/28)은 HAT ID용이다. BCM14/15의 직렬 설정과 BCM18–21의 I²S 설정을 확인한다. `"i2s": true`는 키패드와 트리오 부저의 BCM19에 충돌한다. `reserved_pins`에 선언된 핀도 다른 장치가 사용하면 프로필이 거절한다.

Pi GPIO 신호는 3.3 V이며 5 V에 직접 연결하면 손상될 수 있다. 모듈의 VCC 허용 전압과 DATA/OUT 및 풀업 전압을 각각 확인한다. MCP3008의 VREF와 전원·GND를 확인하고 LDR과 VRy의 아날로그 신호를 VREF 범위 안에 유지한다. [Raspberry Pi 헤더·전기 사양](https://www.raspberrypi.com/documentation/computers/raspberry-pi.html#gpio) · [Microchip MCP3008](https://www.microchip.com/en-us/product/MCP3008)

## 관측과 조명 보정

| 물리 센서 | 대화에 전달하는 양 | live 유효 시간 |
| --- | --- | --- |
| MCP3008 CH0의 LDR | 보정된 상대 밝기 % | 2초 미만 |
| DHT11 | 온도 °C, 상대 습도 % | 12초 미만 |
| BH1750 선택 장치 | 조도 lx | 2초 미만 |
| ADXL345 선택 장치 | 기울기 ° | 2초 미만 |

센서 화면은 원시 ADC와 상대 밝기를 함께 표시한다. 어두울 때와 밝을 때의 raw를 각각 보정점으로 지정한다. ADC 값이 밝을 때 작아지는 회로는 `dark > bright` 순서로도 보정할 수 있다. 상태 API의 `data.raw`에는 ADC 카운트, `data.percent`에는 프로필 극성을 적용한 장치 기본 %가 들어 있다. live 샘플의 `calibrated_percent`에는 현재 보정점을 적용한 정수 %가 들어 있다. 같은 보정값을 센서 화면, 현재 밝기 질문, 졸림 반응, 조명 안내에 사용한다. 졸림은 12% 미만에서 300ms 확인 후 시작하고 20% 이상에서 해제한다. 조명 안내는 25% 미만이 15초간 이어질 때 표시하며, 35% 이상이 5초간 이어지고 안내 간격이 5분 이상이면 다시 표시할 수 있다. 보정 변경 후 졸림 반응은 새 샘플에서 다시 판정한다.

일반 대화에서 “지금 밝기/온도/습도는?”은 준비 상태의 신선한 하드웨어 관측으로 로컬에서 답한다. 단위를 지정해 lux를 요청하면 BH1750의 관측이 필요하다. “조도(lx)와 습도(%)”처럼 함께 물으면 단위가 붙은 항목에 각각 적용한다. 실외 측정을 요청하면 센서의 설치 위치가 확인되지 않아 해당 값을 확인할 수 없다고 답한다. DHT11이 오류 상태이거나 값이 만료된 경우 최신 온습도를 확인할 수 없다고 답한다. 모의·재생은 각각 해당 장치 모드와 출처로 센서 화면에서 확인한다.

## Pi에서 첫 재검증

1. 현재 웹 프로세스가 사용한 `--device-profile` 경로의 JSON에서 장치, BCM 번호, ADC 채널, 극성, I²C 주소와 `reserved_pins`를 확인한다. 적용한 설정만 기록한다.
2. `pinctrl get 2-27`, `gpioinfo`, `cat /sys/class/tty/console/active`로 핀 기능·사용자·활성 콘솔을 확인한다. 현재 부트 설정 및 그 설정이 포함하는 파일에서 I²C, SPI, UART, 1-Wire, I²S 관련 항목을 확인한다. `/dev/i2c-1`과 `/dev/spidev0.0`은 이 예시의 장치 노드다. [Raspberry Pi GPIO 점검 자료](https://pip.raspberrypi.com/categories/685-app-notes-guides-whitepapers/documents/RP-006553-WP/A-history-of-GPIO-usage-on-Raspberry-Pi-devices-and-current-best-practices.pdf)
3. 전원을 끈 뒤 헤더 방향, 점퍼, 모듈 표기와 공통 GND가 보이는 배선 사진을 남긴다. 전원을 켠 상태의 점검에서는 앱의 센서 화면을 사용한다. 외부 도구가 I²C나 ADC에 직접 명령을 보내는 검사가 필요하면 앱을 먼저 정상 종료한다.
4. 센서 화면에서 LDR을 밝히고 가려 raw와 % 변화를 확인한다. 복귀 후 보정값과 Y축을 확인하고 밝기 질문을 한 번 한다. DHT11의 실제 갱신과 온도·습도 질의를 확인한다. 실측 기록에 시점, 프로필, 출처와 단위를 남긴다.

## 선택 장치

현장에 ADXL345 또는 BH1750이 있으면 기존 드라이버로 하나씩 사용한다. ADXL345는 `"adxl345": true`로 I²C1 `0x53`을 선택하고, 실제 주소가 다르면 JSON에 10진수 `29`(`0x1D`)를 지정한다. BH1750은 `"bh1750": true`로 `0x23`을 선택하며 대체 주소는 `92`(`0x5C`)다. OLED와 같은 I²C 버스에서 각 주소가 서로 다르면 BCM2/3을 공유한다. ADXL345를 선택한 경우 정지 상태에서 기울이고 내려놓아 각도·캐릭터 반응을 확인한다. BH1750을 선택한 경우 상대 밝기 %와 별도로 lx를 확인한다. [Analog Devices ADXL345 가이드](https://www.analog.com/en/resources/app-notes/an-1077.html)

TTP223의 BCM23과 ToF의 선택적인 XSHUT용 BCM24는 부품·전원·OS 점유가 확인된 이후의 후보다.
