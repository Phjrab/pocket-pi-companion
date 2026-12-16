# 센서 사용 현황 (Desk Mate, 2026-12-10)

이 문서는 실제 배포 경로에서 각 장치를 누가 언제 읽고 어디에 쓰는지 정리합니다. 모든 경로는 `software/` 기준이고, 행 번호는 브랜치 `chore/sensor-audit` 기준입니다.

## 배포 경로와 레거시 경로

- **배포 경로는 `pocket_pi/web/hardware/`입니다.**
  - 진입점: `pocket_pi.web.application` → `pocket_pi/web/devices.py` (DeviceService).
  - Pi의 배포본은 `~/pocket-web-hand-ui-1h8or4dc/`이고, 배선 프로필은 같은 폴더의 `wiring-live.json`입니다. 2026-12-10에 읽기 전용으로 확인했습니다.
- **`pocket_pi/hardware.py`와 `docs/HARDWARE.md`는 REV E 레거시입니다.**
  - REV E는 SPI LCD, 터치, I2S 마이크/스피커, ADXL345, BH1750로 구성된 이전 보드입니다.
  - 지금 이 경로를 쓰는 것은 Tk 앱 `pocket_pi/app.py`와 테스트 `tests/test_core.py`, `tests/test_hdmi.py`, `tests/test_web_sensor_observations.py`뿐입니다. 웹 앱은 import하지 않습니다.
- **제안: 레거시를 분리합니다.**
  - 1단계: `pocket_pi/legacy_rev_e/`로 옮기고 문서 맨 위에 "레거시"라고 표시합니다.
  - 2단계: Tk 앱을 더 이상 쓰지 않는지 확인한 뒤 삭제합니다.
  - **삭제는 사용자 승인 후에만 진행합니다. 이 브랜치에서는 아무것도 옮기거나 지우지 않았습니다.**

## 배포 프로필

`wiring-live.json`의 내용입니다.

```json
{"adc": {"x_channel": 2}, "question_button": true, "joystick_button": true, "dht11": true,
 "keypad": true, "led": true, "oled": true, "buzzer": {"pins": [12, 13, 19]}}
```

- 나머지 값은 `pocket_pi/web/hardware/profile.py:5` DEFAULTS를 따릅니다.
- `bh1750`과 `adxl345`는 프로필에 없으므로 비활성입니다.
- 브레드보드에는 스피커와 I2S가 없습니다. 효과음은 부저로 냅니다.

## 표: 장치/채널별 읽기·주기·소비처

샘플링 루프는 `web/devices.py:143`의 `run()`이 20ms마다 `tick()`을 돌리는 구조입니다. 장치마다 실제 주기는 `web/hardware/live.py:15`의 SAMPLE_PERIOD로 정합니다.

모든 샘플은 다음 순서로 처리됩니다.

1. `web/devices.py:196` `_feed`
2. 자가진단 모니터 (`web/hardware/selftest.py`)
3. `web/hardware/input.py:164` `Inputs.add`

| 장치/채널 | 읽는 코드 | 주기 | 소비처 |
|---|---|---|---|
| MCP3008 CH0 LDR (`light_relative`) | `web/hardware/live.py:173` (raw, percent) | 50ms | ① 밝기 밴드 반응: `input.py:195` → `light_advice.py:30` RelativeLight (어두움 28/30%, 밝음 34/32%) → `devices.py:243` sleepy/joy 표정<br>② 어두움 안내 (15초 유지, 5분 쿨다운): `devices.py:176`, `light_advice.py:55`<br>③ 홈 화면 밝기 표시: `static/ui/ambient.mjs:20`<br>④ 대화 관측: `web/hardware/observations.py:10` → `device_facts.py`<br>⑤ 도구 > 센서 보기: `static/tools/tools.mjs:288`<br>⑥ 자가진단 |
| MCP3008 CH1 조이스틱 Y | `live.py:178` (raw_y, y) | 50ms | ① 화면 이동 previous/next: `input.py:212` → `joystick.py` NavigationStick → `devices.py:232` 이벤트 → `static/ui/desk.mjs` handleJoystick<br>② 센서 보기: `tools.mjs:297`<br>③ 자가진단 |
| MCP3008 CH2 조이스틱 X | `live.py:178` (raw_x, x) | 50ms | ① **이 브랜치 전에는 Y가 있으면 무시됐습니다.** 지금은 left/right로 씁니다. 홈에서는 캐릭터를 전환하고, 대화·도구 패널에서는 서로 전환합니다 (`static/ui/joystick.mjs` sideAction).<br>② 센서 보기<br>③ 자가진단 |
| 조이스틱 버튼 GPIO27 | `live.py:186` | 20ms | ① 클릭은 activate (홈에서는 즐겨찾기 반응), 길게 누르면 back/메뉴: `input.py:219` → `sensor_input.py:95` Device.react<br>② 자가진단 |
| 문제 버튼 GPIO5 | `live.py:186` | 20ms | ① 문제 모드 열기와 이전 화면 복귀 · `input.py` → `devices.py`의 `open-study` → `desk.mjs`<br>② 자가진단 |
| 키패드 4×4 (행 6,16,20,21 / 열 22,26,18,25) | `live.py:190` (고스팅 검사 `live.py:27`) | 20ms | ① 키패드 콘솔 (피아노, 두더지, 산수, 퀴즈): `input.py:191` → `devices.py:226`, `web/hardware/keypad.py:141`<br>② 키패드 도구 열기: `tools.mjs:395`<br>③ 자가진단 |
| DHT11 GPIO17 | 별도 프로세스 `web/hardware/dht_worker.py`가 3초마다 읽고, `live.py:48`이 폴링하며 12초 동안 값이 없으면 오류 | 3초 | ① **덥다·습하다·춥다 반응 (이 브랜치)**: `input.py:209` → `web/hardware/climate.py` → `devices.py:243` → `config/expressions.json` hot/humid/cold<br>② 대기 중 OLED 온습도 화면: `devices.py:190`, `outputs.py:159`<br>③ 홈 화면 온습도 표시: `ambient.mjs:21`<br>④ 대화 관측과 센서 블록: `observations.py:11`<br>⑤ 센서 보기: `tools.mjs:294`<br>⑥ 자가진단 |
| 부저 GPIO12, 13, 19 | 출력 | – | 피아노, 음악, 트리 멜로디, 자가진단 (`outputs.py` 큐, 최대 5개) |
| LED GPIO14 | 출력 | – | 즐겨찾기와 LED 명령 (8초), 트리 조명, 자가진단 (`outputs.py:132`) |
| OLED SSD1306 0x3C | 출력 | 프레임 단위 | 대기 중 온습도, 그림, 키패드 화면, 트리, 자가진단 체크무늬 (`outputs.py:146`) |
| BH1750, ADXL345 | `live.py:200` | 100ms | **배포 프로필에서는 비활성입니다.** 코드만 남아 있습니다 (`devices.py:29` light→sleepy, tilt→surprise, `observations.py:13`). |

## 쓰이지 않는 입력과 제안

| 입력 | 현재 | 제안 |
|---|---|---|
| 조이스틱 X (CH2) | 배선돼 있고 값도 읽었지만, Y가 있으면 버렸습니다. | **사용합니다 (이 브랜치).** 캐릭터 전환과 패널 전환에 씁니다. |
| DHT11 반응 | 30°C / 80%를 넘으면 바로 comfort 반응이 나왔습니다. 실내에서는 거의 발동하지 않았습니다. | **사용합니다 (이 브랜치).** 28°C 또는 70%가 60초 유지되면 덥다·습하다 반응, 18°C 이하면 춥다 반응을 냅니다. 히스테리시스를 두고, 반응 사이 간격은 최소 10분입니다. |
| 센서 관측의 대화 반영 | 직접 묻는 질문 ("센서가 읽은 온도 알려 줘")만 결정적인 답변으로 처리했습니다. 간접 질문 ("방 좀 덥지 않아?")은 모델이 수치를 지어낼 수 있었습니다. | **선택 사용 (이 브랜치)**: `text_chat.sensor_block: true`. 비교 결과는 아래 "대화 센서 블록"에 있습니다. |
| BH1750, ADXL345 코드 경로 | Desk Mate에는 이 장치가 없습니다. | 제거보다는 유지를 제안합니다. 다른 프로필에서 쓸 수 있고, 프로필에 없으면 "비활성"으로 표시되어 해가 없습니다. |
| `SENSOR_INTENTS`의 `touch` / `longpress` | 웹 프로필에 터치 장치가 없어 `touch`는 쓰이지 않습니다. `longpress`는 조이스틱 버튼에서 back으로 먼저 처리됩니다. | 제거 후보입니다. Tk 레거시와 공유하므로 레거시를 분리한 뒤에 정리합니다. |
| MCP3008 CH3–CH7 | 배정되지 않았습니다. 읽는 코드도 없습니다. | 비워 둡니다. 새 아날로그 센서를 붙일 때 프로필에 채널을 추가하는 방식으로 씁니다. |
| BH1750 대 LDR | 같은 역할(밝기)을 합니다. 배포 프로필에서는 LDR만 켜져 있습니다. | Desk Mate는 LDR만 씁니다. BH1750은 위 행과 같이 코드만 유지합니다. |
| 문제 버튼 | 한 번 누르면 문제 모드가 열리고, 다시 누르면 문제 모드 카메라가 꺼지고 이전 화면으로 돌아갑니다. | 유지합니다. 자가진단으로 배선만 확인합니다. |

## OLED 대기 화면

**메뉴 → 책상 환경 → OLED 화면**에서 **메인 화면 캐릭터 따라가기**를 선택합니다. 홈에서 선택한 10종의 캐릭터를 표시하고 게임, 그림, 트리 이벤트가 끝나면 돌아옵니다. 온습도 또는 Pocket 캐릭터 하나를 고정할 수도 있습니다.

## 자가진단 `/selftest`

- 메인 화면에서 **메뉴 → 책상 환경 → 하드웨어 자가진단**을 엽니다. 같은 탭에서 진단을 마친 뒤 **메인 화면으로**를 누릅니다.
- 각 단계와 통과 조건:
  - LDR: raw 값이 300 이상 변하면 통과입니다.
  - 부저, LED, OLED 체크무늬: 사람이 예/아니오로 답합니다.
  - 키패드: 16개 키가 모두 눌려야 통과입니다.
  - 조이스틱: 배선된 축마다 100 이하와 923 이상에 닿아야 통과입니다.
  - 스틱 버튼과 문제 버튼: 눌림이 감지되면 통과입니다.
  - DHT11: 최신 값이 12초 이내면 통과입니다.
- 프로필에 없는 장치는 "DISABLED"로 표시하며, 실패로 치지 않습니다.
- 결과는 `~/.local/share/pocket-pi-web/selftest-YYYYmmdd-HHMMSS.json`에 저장합니다.
  - 기록 항목: 시각, 커밋, 모드, 프로필, 장치 상태.
  - 커밋은 `POCKET_REVISION`, 상위 폴더의 `REVISION` 파일, git 순서로 찾습니다.
- 출력은 실제(live) 장치가 ready일 때만 냅니다. 기존 부저 큐와 LED 창을 그대로 쓰고, OLED는 4초 동안 다른 화면보다 우선합니다.

## 대화 센서 블록 (환각 비교)

- 측정 스크립트: `scripts/evaluate_sensor_grounding.py`
  - 질문: persona-quality의 core 9개와 holdout 5개, 그리고 모델까지 전달되는 간접 질문 7개입니다.
  - 캐릭터: 3명.
  - 조건: 블록 끔/켬 × 관측 없음/고정 관측값(26 °C, 55 %, 밝기 40 %).
  - 환각 판정: 그 조건에서 관측하지 않은 온도, 습도, 밝기, lx 수치를 말한 답변 수를 셉니다.
- 결과는 `docs/verification/sensor-grounding-20261210/` 참고. 실모델 측정을 하지 못했다면 그 README에 이유가 적혀 있습니다.
