# Pocket Pi 시연 실행과 복구

이 절차는 Raspberry Pi OS의 비공개 통합 checkout 루트에서 실행한다. 화면은 같은 Pi의 Chromium에서 연다. 설치 및 기존 배포 경로는 [웹 통합 실행 기록](../../desk_mate_integration/RUNBOOK.md)과 [음성 배포 기록](../../software_refresh/VOICE_ON_PI.md)을 따른다.

현재 실물 Pi에서 실행 중인 서비스의 재시작, 재부팅 후 수동 실행과 기존 서비스 복구는 [Pi 5 현장 실행 기록](PI5_LIVE.md)을 따른다.

## 준비와 시작

```sh
python3 -m venv --system-site-packages .venv-web
.venv-web/bin/python -m pip install './software[web,pi]'
install -d -m 700 "$HOME/.config/pocket-pi-demo"
cp -n docs/demo_ready/20261201/demo.example.json "$HOME/.config/pocket-pi-demo/demo.json"
cp -n docs/demo_ready/20261201/device-profile.example.json "$HOME/.config/pocket-pi-demo/device-profile.json"
```

복사본의 원본 경로, 음성 프로필, 모델 경로, 카메라 장치, 포트를 Pi의 설치 상태에 맞춘다. 파일 경로는 `~`부터 시작하거나 시연 JSON이 있는 폴더를 기준으로 쓸 수 있다. 음성 프로필 안의 실행 파일과 모델에는 Pi에서 사용하는 절대 경로를 권장한다. 설정 예시의 Y-only 배선은 CH0 조도, CH1 VRy, X 미연결이다. 실제 배선에 맞는 프로필을 사용한다. DHT11을 선택하면 같은 Python 환경에서 `board`와 `adafruit_dht`도 사용할 수 있어야 한다.

- `settings: null`은 기본 시연 화면인 치이카와·자동 배경·애니메이션 켜짐과 기본 음량을 사용한다. 다른 캐릭터나 음량이 필요하면 시연 전용 설정 JSON을 지정한다.
- `llama`가 있으면 해당 음성 프로필의 단일 로컬 엔드포인트에서 설정된 모델 별칭을 먼저 검사한다. 일치하는 서버가 없고 포트가 비어 있으면 예시의 llama-server와 GGUF를 실행한다. 이미 운영 중인 서버만 사용하려면 `llama`를 제거한다.

```sh
DEMO_CONFIG="$HOME/.config/pocket-pi-demo/demo.json"
.venv-web/bin/python software/scripts/demo_ready.py doctor --config "$DEMO_CONFIG"
.venv-web/bin/python software/scripts/demo_ready.py run --config "$DEMO_CONFIG"
```

`doctor`에서 원본 3종, 웹 포트, 대화/음성 프로필, 모델 별칭 또는 모델 파일, 선택 장치의 드라이버와 접근 권한, 카메라, ALSA 입력·출력 이름, 로컬 OCR과 풀이 API 설정 형식을 확인한다. `run`도 같은 진단을 수행한다. `READY`가 표시되면 안내된 루프백 주소를 **시연 전용 Chromium 프로필**에서 연다. 같은 호스트 주소의 다른 Pocket 웹 앱과 쿠키가 섞이지 않도록 별도 프로필을 쓴다. 조이스틱 입력을 소유할 시연 탭 하나를 전경에 둔다.

시연 전 실제 화면에서 조이스틱의 중립·방향·버튼 해제, LDR과 DHT11 갱신, 카메라 미리보기, 짧은 한국어 마이크 입력, HDMI 재생을 한 번씩 확인한다. 드라이버 준비 및 ALSA 목록 확인과 별도로 실제 샘플·프레임·소리를 확인하는 단계다. 다른 컴퓨터에서 Pi의 웹 화면을 볼 때는 기존 실행 기록의 SSH 포워딩을 사용한다. 앱의 음성 출력은 Pi에서 재생된다.

## Pi 키오스크에서 손 제스처 사용

손 제스처의 고정 버전 JavaScript, WebAssembly, 모델은 웹 앱과 함께 배포된다. 위의 웹 앱 설치 명령을 사용하거나 해당 릴리스 wheel을 설치하면 된다. Chromium이 현재 Pocket Pi 주소의 `/static/hand/vendor/` 아래에서 세 종류의 파일을 읽는다. 모델을 Pi에 따로 설치하거나 첫 실행에 인터넷에서 내려받는 단계는 없다. 배포용 wheel을 만들기 전에는 소스에 세 종류의 자산이 있는지 확인하고, checkout 루트에서 웹 패키징 검사를 실행한다.

```sh
find software/pocket_pi/web/static/hand/vendor -type f -print &&
  python3 software/scripts/verify_web_integration_wheel.py
```

1. Pi 그래픽 세션에서 시연용 Chromium 프로필을 사용해 먼저 일반 창으로 `http://127.0.0.1:8802/`를 연다. 평소 키오스크 주소가 `http://localhost:8802/`라면 준비할 때도 그 주소를 사용한다. 카메라 권한은 주소의 호스트와 포트, 브라우저 프로필별로 적용된다. 이 로컬 주소에서 브라우저 카메라 권한을 요청할 수 있다. [W3C 보안 컨텍스트](https://www.w3.org/TR/secure-contexts/#is-origin-trustworthy) · [Chrome 사이트 권한 안내](https://support.google.com/chrome/answer/114662)
2. 홈에서 **손동작**을 켜고 Chromium에 카메라 사용을 허용한다. 준비 안내가 나오면 손을 카메라 앞에 펴고 표시점을 캐릭터 위로 옮긴 뒤 엄지와 검지를 모아 잡는다. 손을 움직이고 두 손가락을 펴서 놓는다. 확인이 끝나면 **손동작**을 다시 눌러 카메라를 해제한다. 일반 창을 닫고 동일한 프로필과 주소로 기존 키오스크를 다시 연다. 수동으로 시작해야 한다면 다음 명령을 Pi의 그래픽 터미널에서 실행한다. 실행 파일 이름이 `chromium-browser`인 설치에서는 그 이름을 사용한다.

   ```sh
   chromium --user-data-dir="$HOME/.local/share/pocket-pi-demo-chromium" --kiosk 'http://127.0.0.1:8802/'
   ```

   수동 명령의 프로필을 쓸 계획이라면 첫 권한 확인 때도 같은 명령에서 `--kiosk`만 빼고 실행한다.
3. **문제 모드**를 열면 홈의 손동작 카메라가 종료된다. 공부 화면에서 **이 기기의 웹캠** 또는 **Pi 서버 카메라**를 고르고 별도로 **카메라 켜기**를 누른다. 공부 미리보기를 닫고 홈에 돌아오면 필요할 때 **손동작**을 다시 켠다. 키오스크 브라우저의 카메라 권한은 손동작과 **이 기기의 웹캠**에 적용된다. **Pi 서버 카메라**는 웹 서버의 `--camera-device`와 장치 접근 권한을 사용한다.
4. 시연 후 손동작을 끈다. 저장한 카메라 권한까지 해제하려면 키오스크를 나와 같은 프로필의 일반 창에서 주소 왼쪽 사이트 정보 → **사이트 설정**을 열고 카메라를 기본값(다시 묻기)으로 되돌리거나 차단한 뒤 페이지를 새로 고친다. [Chrome 카메라 권한 안내](https://support.google.com/chrome/answer/2693767)

카메라가 열리지 않으면 같은 주소와 프로필의 일반 창에서 권한과 선택된 카메라를 확인한다. Pi가 장치를 인식하는지 보려면 `v4l2-ctl --list-devices`를 실행한다(`v4l-utils` 설치 시 사용 가능). 장치가 표시되는데 사용 중이라면 다른 Chromium 탭이나 공부 모드의 미리보기를 닫는다. 필요하면 `fuser -v /dev/video0`에서 실제 장치 경로를 사용해 점유 프로세스를 확인한다. 카메라 권한을 허용한 뒤에도 모델이 준비되지 않으면 Chromium 개발자 도구의 네트워크 탭에서 `/static/hand/vendor/` 파일들의 응답을 확인한다. 404가 있으면 키오스크 주소가 새로 배포한 웹 앱을 가리키는지, 설치한 wheel에 자산이 들어 있는지 확인한다.

## 문제 모드와 한글·영어 OCR

Pi에서 로컬 OCR을 사용할 경우 아래와 같이 Tesseract와 한글·영어 언어 데이터를 설치한다. `tesseract --list-langs` 출력에 `kor`와 `eng`가 모두 있는지 확인한다. [Debian Tesseract 패키지](https://packages.debian.org/stable/graphics/tesseract-ocr) · [Tesseract 설치 문서](https://tesseract-ocr.github.io/tessdoc/Installation.html)

```sh
sudo apt update
sudo apt install tesseract-ocr tesseract-ocr-kor tesseract-ocr-eng
tesseract --list-langs
```

언어 자동 선택을 지원하는 버전에서는 `unset POCKET_STUDY_OCR_LANG` 상태로 웹을 시작한다. 두 언어가 있으면 `kor+eng`, 하나만 있으면 설치된 언어를 사용한다. 이전 버전에서 한글·영어를 함께 사용하거나 시연 언어를 직접 지정할 때는 두 언어 데이터가 있는 상태에서 `export POCKET_STUDY_OCR_LANG=kor+eng`를 설정한다. 설치나 환경을 변경한 뒤 웹을 다시 시작한다. 필요하면 테스트용 사진을 `tesseract /path/to/test-photo.png stdout -l kor+eng`으로 읽어 글자 인식을 확인한다.

외부 풀이를 사용할 경우 OpenAI Responses API에 접근할 수 있는 키와 이미지 입력을 지원하는 모델 ID를 웹 서버 환경에 설정한다. 전경 실행이라면 Pi의 Bash 터미널에서 아래와 같이 값을 입력한 뒤 같은 터미널에서 `doctor`와 `run`을 실행한다. 기존 서비스로 시연하는 경우 [Pi 5 현장 실행 기록](PI5_LIVE.md)의 실행 경로에서 서버 환경을 설정한다.

```bash
read -r -s -p 'Study API key: ' STUDY_API_KEY
printf '\n'
read -r -p 'Image-capable Responses API model ID: ' STUDY_MODEL
export STUDY_API_KEY STUDY_MODEL
```

앱은 `STUDY_API_KEY`를 먼저 읽고 비어 있으면 `OPENAI_API_KEY`를 읽는다. 모델은 `STUDY_MODEL`, `POCKET_STUDY_MODEL` 순서다. 키는 저장소, 시연 JSON, 브라우저에 넣지 않는다. 실행기 진단은 언어 데이터와 키·모델 형식만 확인하며 API 요청을 보내지 않는다. 기동 후 별도 터미널에서 `curl -fsS http://127.0.0.1:8802/api/study/status`를 실행하면 `ocr`와 `ready`로 서버의 기능 상태를 볼 수 있다. 다른 포트로 실행했다면 해당 포트를 사용한다. `ready`는 API 인증이나 모델 접근 확인을 대신하지 않는다.

| 조작 | 처리 범위 |
| --- | --- |
| 촬영·자동 촬영·파일 선택 | 사진을 미리보기에 올린다. |
| **사진 글자 읽기** | Pocket Pi 웹 서버의 Tesseract가 사진을 읽는다. 인식한 글자를 **문제 내용**에서 검토하고 수정한다. API 키 없이도 사용할 수 있다. |
| **풀이 요청** | **문제 내용**의 텍스트와 미리보기에 남아 있는 사진을 외부 풀이 API로 보낸다. 글자만 보낼 때는 제출 전에 **사진 지우기**를 누른다. OCR이 없어도 사진을 선택하여 제출할 수 있다. |
| 풀이의 후속 질문 | 별도 제출 동작에서 현재 문제의 원문과 풀이를 문맥으로 사용한다. 처음 제출에 사진이 포함됐다면 후속 요청에도 원래 사진이 함께 전달될 수 있다. |

시연에는 공유가 승인된 문제를 사용한다. API 접속을 사용할 수 없는 경우 로컬 OCR과 사진·텍스트 준비 화면까지 예행한다.

## 4분 시연 순서

| 시간 | 동작 | 예상 화면·출력 | 현장 복구 |
| --- | --- | --- | --- |
| 0:00–0:40 | 홈에서 Y축 위·아래를 한 번씩 움직이고 중앙으로 돌린다. 버튼을 짧게 눌렀다 뗀다. | 선택기 순서로 캐릭터가 바뀌고, 짧은 교감 반응 후 홈이 유지된다. | 스틱과 버튼을 놓고 시연 탭을 전경에 둔다. 캐릭터 선택기는 터치로도 쓸 수 있다. |
| 0:40–1:20 | 버튼을 길게 눌렀다 떼어 메뉴를 연다. Y축으로 **집중 시간**을 찾고 짧게 눌러 선택한다. 시간 조정 후 짧게 눌러 시작하고, 다시 눌러 일시정지·재개한다. | 메뉴의 선택 표시와 타이머 동작이 화면에 보인다. 길게 눌러 상위 화면으로 돌아가도 실행 중인 타이머는 이어진다. | 화면을 바꾼 후 스틱을 중립으로 돌리고 버튼을 놓는다. 메뉴와 집중 시간은 도크에서 터치로 열 수 있다. |
| 1:20–2:15 | **센서**에서 조명과 온습도를 보여 준다. LDR에 잠깐 빛을 비춘 뒤 가려 상대 밝기 변화를 보여 준다. | 상대 밝기 %와 DHT11 온도 °C·습도 %가 각각 표시된다. 밝기 안내까지 보여 줄 경우 리허설에서 보정한 어두운 상태를 15초 유지한다. | 새 샘플이 올 때까지 기다리고 센서 상태를 확인한다. 사용 가능한 측정만 보여 준다. |
| 2:15–3:15 | 하치와레나 치이카와의 **대화 → 마이크**에서 “비 오는 날에는 뭘 챙길까요?”라고 말한다. | 녹음·변환·응답·재생 단계가 표시되고 일반 대화는 로컬 모델에서 처리된다. 재생은 Pi HDMI에서 들린다. | 오래 걸리면 **취소** 후 같은 문장을 텍스트로 보낸다. |
| 3:15–4:00 | **문제 모드**에서 사진이나 텍스트를 준비한다. OCR을 시연할 때는 **사진 글자 읽기**로 문구를 확인하고 원하는 제출 자료를 남긴 뒤 **풀이 요청**을 누른다. | OCR 결과는 **문제 내용**에 표시된다. 외부 풀이 요청 뒤 해당 문제의 진행 상태나 풀이를 볼 수 있다. | OCR을 사용할 수 없으면 사진을 직접 제출하거나 텍스트를 쓴다. API 설정이나 연결이 없으면 문제 준비 화면까지 보여 준다. |

## 시연 시작 화면·정지·대체 실행

- **시작 화면으로 복귀**하려면 시연 터미널에서 `Ctrl+\`를 한 번 누른다. 새 `READY`가 표시되면 시연 탭에서 `Ctrl+R`을 눌러 기본 홈을 다시 연다. 웹 시연 인스턴스의 일시적인 타이머·대화·문제 상태가 초기화된다. 별도 개인 앱과 설정 파일에는 영향이 없고, 로컬 모델은 계속 실행된다.
- **정지**하려면 시연 터미널에서 `Ctrl+C`를 누른다. 실행기가 시작한 웹과 전용 모델을 종료한다. 기존 모델을 재사용한 경우에는 그 모델이 계속 실행된다. 웹 또는 모델 포트가 이미 쓰이고 있으면 점유 프로그램을 확인해 원래 터미널에서 정상 종료하거나 시연 설정을 조정한다.
- **웹·모델 기동 실패** 시 README와 기존 실행 기록의 동일한 설정으로 해당 프로그램을 직접 시작해 로컬에서 오류를 확인한다. 실행기는 자식 프로세스의 출력을 저장하거나 표시하지 않는다. 기동 경로가 복구되면 해당 수동 프로그램을 자신의 터미널에서 종료하고 `doctor`부터 다시 실행한다.
- **실장치 대체**가 필요하면 시연 JSON의 복사본에서 `device_profile`을 제거하고 `devices`를 `replay`로 지정한다. `replay`에는 checkout의 `software/examples/sensor-input/web-y-only.jsonl` 절대 경로를 넣는다. 홈 캐릭터 전환과 빠른 메뉴 조작을 보여 주는 합성 입력이다. 화면과 마우스 위주 예행은 `devices: "none"`으로 하고 `replay`도 제거한다. 카메라가 없으면 `camera_device: null`을 쓴다.
- **로컬 모델 없이 화면만 예행**할 때는 `profile`을 checkout의 `software/pocket_pi/config/example.json` 절대 경로로 지정하고 `llama`를 제거한다. 원본 파일은 같은 검증을 거친다. 원래 바탕화면 앱은 시연을 정지한 후 기존 아이콘으로 다시 연다.

## Mac에서 Y-only 합성 입력 예행

Mac에서 확인한 원본 설치 경로와 Flask가 설치된 `python3`를 사용한다. 아래 명령을 복사해 실행하고, 시연 전용 Chromium 프로필에서 http://127.0.0.1:18802/ 를 연다.

```sh
cd '/Users/hajoonpark/robot dog/pocket-pi-companion'
ORIGINALS='/Users/hajoonpark/robot dog/pocket-pi-reference-20261125/release-original-three-20261125'
PYTHONPATH=software python3 -m pocket_pi.original_ascii --root "$ORIGINALS" --verify
env -u POCKET_SETTINGS -u OPENAI_API_KEY -u STUDY_API_KEY PYTHONPATH=software \
  python3 -m pocket_pi.web.application --port 18802 --originals-root "$ORIGINALS" \
  --profile software/pocket_pi/config/example.json \
  --devices replay --replay software/examples/sensor-input/web-y-only.jsonl
```

시연 탭이 처음 입력 소유권을 얻으면 약 8초 분량의 재생이 시작된다. 탭을 전경에 두고 기다리면 약 2초에 홈의 치이카와가 하치와레로 바뀌고, 약 5초에 긴 버튼 누름을 떼면서 빠른 메뉴가 열린다. 약 7초에는 강조 표시가 **대화**에서 **문제 모드**로 이동한다. 메뉴 선택은 이동만 한다. 다시 보려면 서버를 `Ctrl+C`로 종료한 뒤 같은 명령을 재실행하고 탭을 새로고침한다.

이 파일은 200ms 간격의 가상 Y축·버튼 입력이다. X축은 미연결 상태이며 화면 전환 사이에도 중앙·해제 샘플이 반복된다. Pi의 장치나 센서 측정을 시연할 때는 위의 실장치 절차를 따른다.
