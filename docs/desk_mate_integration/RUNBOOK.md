# 웹 후보 실행과 복구

아래 명령은 Raspberry Pi OS에서 저장소 루트 기준이다. 기본 화면은 같은 Pi에서 http://127.0.0.1:8802/ 로 연다. 키보드·터치로 캐릭터를 고르고 **대화**를 열면 된다.

```sh
python3 -m venv --system-site-packages .venv-web
.venv-web/bin/python -m pip install './software[web]'
.venv-web/bin/pocket-pi-web --help
```

## 홈과 조도 안내

화면 위 선택기로 Pocket·Desk Mate 캐릭터와 배경을 조합한다. 하단 도크에서 문제 모드, 피아노, 게임, 집중 시간, 트리, 센서를 바로 연다. 스노우볼이나 크리스마스 트리 선택은 배경만 바꾼다. 부저·OLED·LED가 있는 트리 이벤트는 별도 버튼을 눌러 시작하거나 중단한다. Desk Mate 캐릭터를 선택했을 때 대화 버튼에 표시되는 Pocket 캐릭터가 대화와 음성을 담당한다.

기본 배경은 Pi 현지 시계로 06:00에 아침, 11:00에 낮, 18:00에 저녁색으로 바뀐다. 고정 배경도 선택할 수 있다. **센서 → 조명 보정**에서 실배선에 맞는 어두움/밝음 기준을 설정한다. MCP3008의 보정된 상대 밝기가 25% 미만으로 15초 지속되면 주변 조명을 밝혀 달라는 안내가 뜬다. 올바른 다음 안내를 위해 밝기가 35% 이상으로 5초 회복되고 최소 5분이 지나야 한다. 이 값은 조도계의 lux 단위와 다르다.

## 원본 캐릭터와 기존 Pi 설정
원본 파일은 원작자 ZIP과 각 캐릭터 파일의 SHA-256을 기존 Pocket 검증기로 확인한다. 실제 장치에서 확인된 원본 경로와 배포 프로필을 다음처럼 읽는다.

```sh
export POCKET_ORIGINALS_ROOT="$HOME/pocket-pi-stage-20261125/three-original"
export POCKET_PROFILE="$HOME/.local/share/pocket-pi-voice/voice.json"
export POCKET_SETTINGS="$HOME/.local/share/pocket-pi-voice/character-settings.json"
.venv-web/bin/python -m pocket_pi.original_ascii --root "$POCKET_ORIGINALS_ROOT" --verify
.venv-web/bin/pocket-pi-web --devices none --port 8802
```

새 기기에서 원본을 준비할 때는 비어 있는 새 디렉터리 경로와 기존 검증기가 지원하는 `--zip /path/to/ascii-meokjakgwi-code.zip`을 지정한다. Pi에서 simple demo가 필요하면 `--devices fake`를 선택한다. 기존 JSONL은 `--devices replay --replay software/examples/sensor-input/demo.jsonl`로 연다. 원본이 없는 경우 웹에서 준비 상태를 확인할 수 있다.

## 로컬 모델과 음성
확인된 Pi 프로필의 텍스트 엔드포인트는 `http://127.0.0.1:18080/v1/chat/completions`이고 모델 별칭은 `local`이다. 기존 로컬 서버가 있으면 그대로 사용한다. 프로필은 기존 음성 입력·ASR·Piper 경로를 사용한다. 서버와 모델 파일이 아래 경로에 있고 18080이 비어 있을 때 한 터미널에서 다음과 같이 시작할 수 있다.

```sh
cd "$HOME/pocket-pi-validation-20261114/local-ai/llama-b12375"
HF_HUB_OFFLINE=1 HF_HUB_DISABLE_TELEMETRY=1 ./llama-server \
  -m ../Qwen3-1.7B-Q4_K_M.gguf --host 127.0.0.1 --port 18080 \
  --alias local -ngl 0 -t 3 -tb 3 -c 2048 -np 1 --jinja \
  --chat-template-kwargs '{"enable_thinking":false}' --no-webui
```

설정·자산 준비와 음성 출력 장치 선택은 [음성 배포 기록](../software_refresh/VOICE_ON_PI.md)을 참고한다. 실제 녹음은 마이크 버튼으로 시작한다. 별도 PC에서 Pi 화면을 볼 때는 `ssh -N -L 18802:127.0.0.1:8802 pi@<Pi주소>`로 연결하고 PC에서 http://127.0.0.1:18802/ 를 연다.

## 공부 도구
서버 프로세스의 환경에 `OPENAI_API_KEY`와 이미지 입력을 지원하는 모델의 `POCKET_STUDY_MODEL`을 설정한다. 키를 저장소 파일이나 브라우저에 쓰지 않는다. 공부 패널에서 문제·사진을 준비한 후 **풀이 요청**을 선택한다. 후속 질문은 그 문제에만 연결된다. 키가 없으면 일반 대화와 로컬 도구는 사용할 수 있다.

## 장치 선택
공부 설정은 `STUDY_API_KEY`, `STUDY_MODEL` 이름으로도 지정할 수 있다. 한국어 OCR을 쓰려면 Pi에 Tesseract와 한국어·영어 데이터를 설치하고 `tesseract --list-langs`에서 `kor`와 `eng`를 확인한 뒤 서버 환경에 `POCKET_STUDY_OCR_LANG=kor+eng`를 지정한다.

GPIO·SPI·I²C를 선택한 Pi에서는 같은 가상환경에 `.venv-web/bin/python -m pip install './software[web,pi]'`로 gpiozero, lgpio, spidev, smbus2를 준비한다. DHT11을 선택하면 이 환경에서 `board`와 `adafruit_dht`도 import할 수 있어야 한다(Adafruit Blinka와 adafruit-circuitpython-dht). 카메라 미리보기에는 해당 장치용 캡처 프로그램도 필요하다.

`--camera-device /dev/video0`은 Pi에 연결된 USB 카메라를 선택한다. GPIO를 사용하려면 배선에 맞는 JSON을 지정한다. 다음 예는 BCM 번호, SPI0 CE0, MCP3008 CH0 조도·CH1 VRy, 부저 세 개가 연결된 Desk Mate 배선이다.

```json
{"adc":true,"question_button":true,"joystick_button":true,"dht11":true,"keypad":true,"led":true,"buzzer":{"pins":[12,13,19]},"oled":true}
```

파일을 예를 들어 `$HOME/desk-wiring.json`에 저장하고, 장치를 점유하는 프로그램을 정상 종료한 뒤 `pocket-pi-web --devices live --device-profile "$HOME/desk-wiring.json" --camera-device /dev/video0`으로 실행한다. GPIO·I²C·SPI 권한과 해당 프로필의 라이브러리가 필요하다. 기존 Desk Mate나 Tk 후보가 장치를 쓰는 동안에는 장치 없는 모드 또는 replay로 실행한다.

## Pi에서 웹 회귀 검사

저장소 루트에서 아래 명령을 실행한다. 원작자 ZIP을 지정하면 설치한 원본의 무결성 검사도 실행된다. C920 USB 미리보기에는 `ffmpeg`가 필요하고 CSI의 `--camera-device rpicam` 경로에는 `rpicam-vid`가 필요하다. 검증한 Pi 5에는 두 프로그램이 모두 있었고 선택형 OCR 실행 파일 `tesseract`는 설치되어 있지 않았다.

```sh
cd software
POCKET_PI_ORIGINAL_ASCII_ZIP="$POCKET_ORIGINALS_ROOT/ascii-meokjakgwi-code.zip" \
  PYTHONPATH=. ../.venv-web/bin/python -m unittest discover -s tests -p 'test_web*.py'
```

## 복구
웹 후보 터미널에서 Ctrl+C를 누른다. 이 실행을 위해 별도로 띄운 로컬 모델과 SSH 포워딩도 각각 해당 터미널에서 종료한다. 기존 Pocket Pi 바탕화면 아이콘과 Tk 진입점으로 돌아간다. 웹 실행 파일을 서비스·자동 시작 항목에 등록하는 단계는 없다.
