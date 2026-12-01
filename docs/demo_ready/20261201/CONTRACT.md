# 12월 시연 입력 계약과 담당

작업 기준은 통합 브랜치 integrate/desk-mate-web-20261129의 159c215066d812282360358cac0a3abf8ee37ac8이다. I0 확인 시 기존 로컬 feat/pi-device-validation-20261114 (90d461e)에는 미커밋 변경이 없었다. Raspberry Pi는 현재 접속할 수 없다.

* I1은 software/pocket_pi/web/hardware/input.py와 같은 디렉터리의 joystick.py, software/tests/test_web_joystick.py, test_web_devices.py 중 기존 조이스틱 단언을 소유한다.
* I2는 web/static/ui/와 web/static/tools/, web/templates/index.html, 새 화면 단위 검사를 소유한다.
* I3은 web/hardware/profile.py, live.py, light_advice.py, 새 observations.py, pocket_pi/device_facts.py와 test_device_facts.py, 새 센서 검사, WIRING.md를 소유한다.
* I4는 web/static/characters/의 stage/bridge, web/companion_voice.py, 전용 측정기와 성능 기록을 소유한다. 재현한 결함만 제품에 반영한다.
* I5는 software/scripts/demo_ready.py, 시연 설정 예시, 새 RUNBOOK.md와 실행기 검사를 소유한다.
* I6은 새 통합 검사와 캡처, presentation_handoff.md, VALIDATION.md를 소유한다. 홈 기준 화면을 먼저 확보하도록 로컬 브라우저를 I6에 배정한다.
* 각자 이 디렉터리 handoffs/I번호.md를 쓴다. 나머지 공유 소스, devices.py, Git 작업과 최종 검증은 I0 담당이다. 작업 경로의 web은 software/pocket_pi/web이다.

## 이벤트

I1 Inputs.add는 조이스틱과 joystick_button에 대해 ("joystick", {"action": "previous" | "next" | "activate" | "back", "input_seq": 샘플 seq})를 반환한다. Inputs.rearm_joystick()은 축의 중립과 버튼 해제를 각각 새로 확인하게 한다. Y 우선, X-only는 X 사용. device_id와 stream_id로 재무장·장애 전에 쌓인 이벤트를 거른다. 다른 버튼·키패드 계약 유지. 기존 Tk/JSONL 원시 축을 보존한다.

I2 단일 장치 폴러는 기존 status에 context_epoch(탭 안에서 단조 증가 정수)를 보낸다. I0는 소유 lease 획득, generation 무효화, epoch 변경 때 재무장 및 큐 경계를 적용한다. 이벤트는 type="joystick", value={action,input_seq}, seq, session_id, generation, context_epoch를 갖는다. I2는 현재 세션·세대·epoch가 일치할 때만 처리하고 화면·편집·포그라운드 변경 직후 epoch를 증가시킨다. 짧게 홈 반응은 POST /api/devices/favorite {generation,client,context_epoch}를 사용한다. 홈 캐릭터 전환은 expected_generation을 보내고 오래된 선택 요청은 서버에서 거부한다. 메뉴/도구/공부 제출은 현재 선택에만 적용한다.

I3은 web/hardware/observations.py의 hardware_observations(current, calibration)를 제공한다. current는 Inputs.snapshot의 전체 맵. I0가 live 모드에서 호출한다. I3이 light_advice.py의 calibrated_percent(raw,dark,bright)를 공통 제공하고 I0는 실제 light_relative 샘플에 calibrated_percent 메타데이터를 더한다. 기기 기본 data.percent와 ADC raw는 보존한다. 캐릭터 반응은 보정된 값을 사용한다. 보정 변경 시 해당 입력의 반응 상태를 해제한다.
