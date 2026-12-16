# 12월 1일 Pi 5 실물 검증과 재시작

Raspberry Pi 5 Model B Rev 1.0에서 통합 브랜치의 `886e89a9687f0d297869df630c8e722be2996151`을 실행했다. 앱을 담은 제품 커밋은 `79ede7e1a5b4a6fcc5338858e94512d3d1a78b42`이다. 기존 Pi의 원본 캐릭터 파일, Python 가상환경, 캐릭터 설정 및 로컬 대화 프로필을 재사용했다. 웹을 교체하고 같은 포트의 HDMI 키오스크를 새로 고쳤다. Pi에서 웹 Python 검사 83개가 통과했다.

![HDMI에 연결된 Pi의 Chromium 홈 화면, 1280×800](captures/pi5-live-home.png)

Pi의 전경 Chromium에서 직접 캡처했다. PNG SHA-256은 `d3d70c1d0c9d45cf7b8aa2f077011fc80000c4a319602b0f6d429b48ef49bc3c`이다.

## 실제 입력과 센서

| 입력 | 현재 배정 | Pi에서 관찰한 결과 |
|---|---|---|
| 상대 밝기 | MCP3008 CH0 | 센서에 관해 질문했을 때 상대 밝기 32%를 반환했다. lux 측정용 BH1750은 비활성이다. |
| 조이스틱 VRy | CH1 | Y축만 켠 상태에서 원시값 1–1023과 홈 캐릭터 전환을 관찰했다. |
| 조이스틱 VRx | CH2 | 사용자가 배선을 연결하고 실행 프로필의 `adc.x_channel`을 2로 설정했다. 중앙에서 X 519, Y 512였고 이후 X 95–1023, Y 267–1023을 관찰했다. 홈과 메뉴는 Y축으로 이동한다. |
| 여유 아날로그 입력 | CH3–CH7 | 현재 프로필에서 5개가 미배정이다. ADC는 입력 장치다. 세그먼트 표시에는 별도의 디지털 출력 또는 I²C 표시 드라이버가 필요하다. |
| 스틱 스위치 | BCM27, 물리 핀 13 | 내부 풀업을 사용하는 독립 디지털 입력이다. 아래에 화면과 버튼 관측을 기록했다. |
| 온습도 | DHT11, BCM17 | 17:51 KST의 센서 대화에서 24.5 °C, 상대 습도 53%를 반환했다. |

앱은 ADC, 스틱 버튼, 문제 버튼, DHT11, 키패드, LED, OLED, 부저 드라이버의 상태를 각각 `ready`로 보고했다. 개별 LED 발광, OLED 표시, 부저 소리는 별도 실물 확인 항목이다. 일반 한국어 질문 1건은 Pi의 로컬 Qwen3-1.7B Q4_K_M으로 6.1초 만에 HTTP 200과 39자 답변을 받았다. 처음 시도한 별도 요청은 HTTP 409였다. 카메라 장치와 ALSA 녹음 장치는 열거되지 않았다. HDMI 재생 장치는 열거됐고 청음은 미검증이다. 공부 API 자격 증명은 설정되지 않았고 실제 풀이 요청은 보내지 않았다.

## 스틱 버튼과 화면

사용자가 스틱 버튼을 눌렀다고 알린 직전 전경 화면은 홈(`panel=none`), 직후에는 대화(`panel=chat`)였다. 직후의 BCM27 샘플은 해제 상태였다. 관측 구간에서 버튼 눌림·해제 한 쌍과 그로 인한 메뉴·타이머 전환을 함께 기록하지 못했다. 실물 버튼으로 타이머 시작까지 확인하는 항목은 남아 있다. 긴 누름·짧은 누름·타이머 일시정지와 재개를 검증한 합성 브라우저 결과는 [검증 기록](VALIDATION.md)에 있다.

## 현재 서비스 재시작

Pi 사용자 `pi`의 터미널에서 실행한다. 웹 재시작으로 현재 대화·타이머가 초기화될 수 있다. 화면에서 `http://127.0.0.1:8802/`를 새로 고치고 시연 탭을 전경에 둔다.

```sh
systemctl --user restart pocket-desk-live-ui.service
systemctl --user is-active pocket-desk-live-ui.service pocket-desk-home.service pocket-pi-demo-local-886e89a.service
```

배포 폴더는 `/home/pi/pocket-web-886e89a-jp52od3e`다. 활성 배선 파일은 `wiring-live.json`이고 CH2 활성화 직전 백업은 `wiring-y-only.json`이다. 활성 파일의 `adc`는 `{"x_channel": 2}`이며 CH0 조도·CH1 Y는 기본값을 사용한다. Y축 전용으로 되돌릴 때는 배포 폴더에서 백업을 활성 파일에 복사하고 웹 서비스를 재시작한다.

웹·키오스크·모델은 사용자 런타임 서비스다. 재부팅으로 해당 서비스가 사라진 경우 아래 명령으로 웹을 직접 실행한 다음 Pi 데스크톱의 Chromium에서 같은 주소를 연다. 기존 서비스가 실행 중이면 위 재시작 절차를 사용한다.

```sh
cd /home/pi/pocket-web-886e89a-jp52od3e
PYTHONPATH="$PWD/software" /home/pi/desk-mate/.venv/bin/python -m pocket_pi.web.application \
  --originals-root "$HOME/pocket-pi-stage-20261125/three-original" \
  --profile "$HOME/.local/share/pocket-pi-voice/voice.json" \
  --settings "$HOME/.local/share/pocket-pi-voice/character-settings.json" \
  --devices live --device-profile "$PWD/wiring-live.json" --port 8802
```

일반 텍스트 대화 모델도 재기동해야 하면 별도 Pi 터미널에서 실행한다. 두 수동 실행은 각각 `Ctrl+C`로 종료한다.

```sh
ai="$HOME/pocket-pi-validation-20261114/local-ai"
HF_HUB_OFFLINE=1 "$ai/llama-b12375/llama-server" -m "$ai/Qwen3-1.7B-Q4_K_M.gguf" \
  --host 127.0.0.1 --port 18080 --alias local -ngl 0 -t 3 -tb 3 -c 2048 -np 1 \
  --jinja --chat-template-kwargs '{"enable_thinking":false}' --no-webui
```

같은 부팅 세션에서 이전 웹 앱으로 복구하려면 기존 작업 폴더 `/tmp/pocket-desk-integration.dB6a1N/ui-live/software`와 기존 배선 파일 `/tmp/pocket-desk-integration.dB6a1N/wiring-live.json`이 남아 있는지 확인한다. 다음 명령은 이번 배포의 서비스 재정의 파일만 제거한다. 복구 후 키오스크 탭을 새로 고친다.

```sh
test -d /tmp/pocket-desk-integration.dB6a1N/ui-live/software &&
  test -f /tmp/pocket-desk-integration.dB6a1N/wiring-live.json &&
  rm "/run/user/$(id -u)/systemd/user/pocket-desk-live-ui.service.d/85-pocket-demo-886e89a.conf" &&
  systemctl --user daemon-reload &&
  systemctl --user restart pocket-desk-live-ui.service
```
