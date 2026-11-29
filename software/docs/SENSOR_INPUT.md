# 센서 없이 입력 재생하기

저장소의 `software/`에서 실행한다. 샘플에는 조이스틱과 버튼, 조도, 접촉, 가속도, 조도계 오류와 복구를 수동으로 구성한 6.2초의 입력이 들어 있다. 앱에서 조이스틱을 재생하면 캐릭터 설정도 바뀌므로 예시는 데모 전용 설정 경로를 쓴다.

```sh
python3 -m pocket_pi.sensor_input --inspect examples/sensor-input/demo.jsonl
python3 -m pocket_pi.app --mode desktop --sensor-replay examples/sensor-input/demo.jsonl --replay-speed 1 --settings /tmp/pocket-pi-sensor-demo/settings.json
python3 -m unittest discover -s tests -p 'test_sensor_input.py' -v
```

첫 명령은 화면 없이 기록된 시각별 동작을 출력한다. 100ms에 오른쪽 이동, 560ms에 반복 이동, 710ms에 왼쪽 이동이 나온다. 잠깐 가린 2600ms에는 밝기 반응이 없고, 어두움이 유지된 3350ms에 7 lux가 전달된다. 5600ms의 오류는 기존 조도 관측을 지운다. 6100ms의 ready 뒤 첫 유효 조도는 6200ms의 77 lux다. 대화 중 시나리오는 앱을 0.25배속으로 열고 초반에 채팅을 시작해 조도·기울기·접촉이 대화를 가로채는지 확인한다.

## 키보드로 새 입력 만들기

다음 명령으로 새 임시 파일을 만든다. 터미널에서 한 줄씩 입력하고 Enter를 누른 시각을 기록한다. Ctrl+D로 마친다.

```sh
sensor_log=$(mktemp)
python3 -m pocket_pi.sensor_input --manual > "$sensor_log"
```

예를 들어 다음 세 줄을 입력한다. 두 번째와 세 번째 줄 사이에 0.3초 이상 둔다.

```text
light desk {"lux":85}
light desk {"lux":5}
light desk {"lux":4}
```

```sh
python3 -m pocket_pi.sensor_input --inspect "$sensor_log"
python3 -m pocket_pi.app --mode desktop --sensor-replay "$sensor_log" --replay-speed 2 --settings /tmp/pocket-pi-sensor-demo/settings.json
```

수동 입력의 출처는 `simulation`이다. 첫 행에는 입력 환경·UTC 날짜·어댑터 버전·샘플링 방식·장치 설정 설명을 담는다.

## JSONL v1과 실물 수집기 연결

수집기는 UTF-8 JSON 객체를 한 줄에 하나씩 기록한다. 공통 필드는 정수 `schema_version=1`, 실행별 `session_id`, 출력 순서 `seq`, 관측까지의 정수 밀리초 `t_ms`, `device_id`, `source`, `type`, `data`다. 실제 측정의 출처는 `hardware`다. 수동·샘플 로그에는 `simulation`, 재생해 내보낸 기록에는 `replay`를 사용한다. 선택 필드인 첫 행의 `metadata` 객체에 날짜, 수집기 버전, 장착 방향, ADC 범위, 보정·디바운스 설정, 샘플 간격을 기록한다.

| type | data | 앱 동작 규칙 |
|---|---|---|
| joystick | 유한한 raw_x, raw_y 및 −1~1의 x, y | +X 오른쪽, +Y 위쪽. 가로가 우세하고 가로 절댓값이 0.35 이상이면 이전/다음 이동. 유지 샘플이 들어오면 450ms 간격으로 반복할 수 있다. 중앙 또는 세로 우세 샘플로 반복을 해제한다. |
| button | 불리언 pressed | 첫 상태는 기준점이다. 이후 눌렀다가 떼면 40ms 이상은 favorite, 650ms 이상은 longpress 한 번. 유효한 해제 직후 40ms 이내 재접촉은 억제한다. 조이스틱 스위치는 별도 ID를 쓴다. |
| touch | 불리언 active | 접촉 시작 시 한 번, 연속 접촉 시 그대로 유지. 새 접촉까지 최소 200ms다. 순간 접촉 모드를 사용한다. |
| light | 유한한 lux ≥ 0 | 어두움 진입은 10 lux 미만, 해제는 15 lux 이상이다. 변화를 300ms 이상 떨어진 연속 샘플로 확인한다. 첫 밝은 샘플은 즉시 전달한다. |
| acceleration | 유한한 ax_g, ay_g, az_g | 정적 중력 기준 X축 기울기 atan2(ax, hypot(ay, az))를 도 단위로 전달한다. 절댓값 25° 초과에서 진입하고 20° 이하에서 해제한다. 영벡터는 동작을 만들지 않는다. |
| status | state, 문자열 reason | error/unavailable/disabled는 해당 장치의 관측과 입력 상태를 폐기한다. ready 후 새 샘플이 와야 다시 관측이 생긴다. |

ADC 원시값은 보존한다. 앱은 수집기가 제공한 정규화 축과 논리 버튼 상태를 사용하고, 위 표의 시간·임계값은 캐릭터 동작 빈도를 제어한다. 수집기에서 이미 보정한 축을 다시 보정할 필요가 없다. 실제 연결 시 센서 담당자가 조이스틱 중심·좌우 부호, 버튼 초기 상태·눌림 극성, 접촉 센서의 순간 모드, 가속도계의 설치 방향·정지 중 1g, 조도계의 lux 단위와 오류 복구를 확인한다. 장치 샘플이 2초 이상 비는 경우 같은 누름이나 자세를 계속 유지했다고 추정하지 않는다. 긴 누름과 유지 중인 관측을 살리려면 유효 샘플을 2초 미만 간격으로 전송한다.

## 재생 시계와 관측

`make_replay(path, speed=1.0)`는 생성 시 로그 전체를 읽고 검증한다. `poll(time.monotonic())`은 파일 접근이나 대기 없이 현재 도달한 이벤트 목록을 돌려준다. 첫 호출에서 재생 시각은 0ms다. 첫 기록이 300ms라면 1배속으로 300ms 뒤에 전달된다. `pause(now)`는 그 시점의 재생 위치를 보존하고 `resume(now)`부터 이어 간다. `set_speed(speed, now)`는 현재까지 이전 배속을 적용한다. 배속은 양의 유한수다. `restart(now)`는 현재 배속을 유지하고, 새 세션 ID와 0ms·빈 관측으로 시작한다.

`replay.path`와 `replay.origin_metadata`가 원본 파일과 원본 세션별 설정을 가리킨다. `replay.observations[device_id]`에는 매 poll 시점의 최신 유효 샘플, 원본 세션·순서·시각·출처와 재생 세션·순서·출처가 있다. `light` 동작을 억제하는 동안에도 원본 lux를 읽을 수 있다. 관측 유효 기간은 로그 시간 2000ms이며, 무입력·만료·장치 오류 때 대체 조도를 생성하지 않는다. 대화에 실제 관측을 전달하는 코드는 이 재생 사전을 실측에 포함하지 않아야 한다.

`replay.last_light_device`에서 해당 poll이 반환한 마지막 조도 동작의 장치 ID를 읽을 수 있다. 조도 동작이 없는 poll과 재시작 직후에는 `None`이다. 앱에 조도를 적용할 때 ID를 저장하면 해당 장치의 관측 만료와 오류를 독립적으로 추적할 수 있다.

같은 원본 세션의 seq는 1부터 증가한다. 번호 사이 누락은 허용하고 중복·역순 및 끝난 세션의 재등장은 오류로 처리한다. 파일 순서대로 재생하되 서로 다른 장치의 약간 이른 관측은 원본 t_ms와 함께 보존한다. 같은 장치의 뒤늦은 데이터는 최신 샘플을 덮어쓰지 않는다. 장치 상태 전환은 출력 순서로 적용한다. 새 원본 세션의 0ms는 앞 세션 마지막 전달 시점이며, 장치 상태는 모두 초기화된다. 파일 형식 오류는 시작 시 경로와 줄 번호로 보고한다.
