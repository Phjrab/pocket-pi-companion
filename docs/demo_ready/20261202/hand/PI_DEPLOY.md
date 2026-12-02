# 12월 2일 Pi 5 배포와 시연

Pi의 Chromium에서 메뉴 → 문제 모드 → **풀이 설정**을 열어 GPT-6.2 Sol 또는 GPT-6.2 Astra를 고른다. 새 브라우저의 기본값은 Sol이다. 현재 선택은 같은 브라우저에 저장되며 다음 풀이와 추가 질문에 적용된다. 글이나 사진은 **풀이 요청** 또는 **추가 질문 보내기**를 누를 때 전송한다. 키는 Pi 사용자 전용 설정에 보관한다.

## 현장 검증

Pi에서 원본 캐릭터 자료를 포함해 웹 검사 90개가 모두 통과했다. Pi의 Chromium에서 기본 Sol을 Astra로 바꾼 뒤 새로고침해도 선택이 유지됐다. 같은 문제의 첫 요청은 Astra, 추가 질문은 Sol로 지정되는 것을 확인했다. 이 화면 검사에서는 두 생성 요청을 브라우저에서 가로채 테스트 답변으로 응답했다. [Pi의 풀이 설정 화면](pi-study-settings.png)

- 손동작 배포본 `ce83e70ff8af33c66744f3ee11edd2874f4f4009`을 Pi 5에서 실행했다. Pi의 Chromium 156에 두 장의 손 사진으로 만든 비디오를 입력했다. 모델이 열린 손과 집기를 구분했고 캐릭터는 오른쪽 129px, 아래 21px 이동했다. 손을 펴고 커서만 옮기자 캐릭터는 그 자리에 남았다. 손동작을 끄자 비디오 트랙이 종료됐다. [Pi 화면 캡처](pi-model-release.png) · [검사 결과](pi-model-check.json)
- 실측 온도 24.5°C, 습도 50%, 상대 밝기 27%, 스틱 중앙 근처 X 524·Y 520을 읽었다. 조이스틱 VRx는 CH2, VRy는 CH1, 조도는 CH0이다.
- Pi의 로컬 OCR에서 한글 두 줄과 수식 `12+34=?`를 읽었다. 두 모델 모두 등록된 키로 OpenAI 모델 정보 조회에 성공했다.
- USB로 연결한 Logitech HD Pro Webcam C920을 Pi에서 자동 감지했다. 문제 모드의 **Pi 웹캠 · 연결됨 → 카메라 켜기 → 지금 촬영**으로 1280×720 영상을 확인했다. 홈의 **손동작**도 같은 C920으로 640×480 영상 27프레임을 수신하고 모델 준비를 마쳤다. 모니터는 미연결 상태였고 현장에서 사람이 손으로 캐릭터를 조작하는 시험은 남아 있다.
- 문제 모드를 열면 Pi 웹캠의 연결 상태가 약 3초마다 갱신된다. 카메라를 켜 둔 동안 웹캠이 분리되면 대기하고, 다시 감지되면 미리보기가 돌아온다. Pi의 별도 검사 세션에서 장치 미감지 → C920 영상 수신 → 캡처 프로세스 중단·장치 미감지 → 같은 미리보기에서 C920 영상 재수신을 재현했다. 이 검사는 소프트웨어로 분리 상태를 만들었다. 실제 USB 케이블을 뺐다 꽂는 시험은 수행하지 않았다. 브라우저 손동작의 장치 변경·취소 등 6개 검사도 통과했다.
- 문제를 제출하기 전까지 촬영은 Pi 안에서 처리한다. 카메라를 끄거나 패널을 닫으면 재연결 대기도 종료된다. Pi에 웹캠이 없어도 문제 사진을 파일로 선택하거나 글로 입력할 수 있다.

## 실행과 복구

Pi의 Chromium에서 `http://127.0.0.1:8802/`를 연다. 같은 부팅 세션에서 웹을 재시작하려면 Pi 사용자 터미널에서 실행한다.

```sh
systemctl --user restart pocket-desk-live-ui.service
systemctl --user is-active pocket-desk-live-ui.service pocket-desk-home.service pocket-pi-demo-local-886e89a.service
```

배포 폴더는 `/home/pi/pocket-web-camera-i_7k7h24`다. 실행 중인 서비스가 없는 상태에서 재부팅 후 수동으로 웹을 시작하려면 다음을 실행한다. 로컬 대화 모델을 시작하는 명령은 [Pi 5 실행 문서](../../20261201/PI5_LIVE.md)에 있다. 이후 Pi의 Chromium에서 위 주소를 연다.

```sh
cd /home/pi/pocket-web-camera-i_7k7h24
set -a
. "$HOME/.config/pocket-pi-study/study.env"
set +a
PATH="/home/pi/pocket-web-ce83e70-asa7kwvi/bin:$PATH" PYTHONPATH="$PWD/software" \
  /home/pi/desk-mate/.venv/bin/python -m pocket_pi.web.application \
  --originals-root "$HOME/pocket-pi-stage-20261125/three-original" \
  --profile "$HOME/.local/share/pocket-pi-voice/voice.json" \
  --settings "$HOME/.local/share/pocket-pi-voice/character-settings.json" \
  --devices live --device-profile "$PWD/wiring-live.json" --camera-device auto --port 8802
```

같은 부팅 세션에서 직전 풀이 모델 선택 배포본으로 복구하려면 아래 명령을 실행한 뒤 Chromium을 새로 고친다. 해당 버전은 카메라 경로를 /dev/video0으로 고정한다.

```sh
cd /home/pi/pocket-web-camera-i_7k7h24
mv "${XDG_RUNTIME_DIR}/systemd/user/pocket-desk-live-ui.service.d/96-pocket-auto-camera.conf" ./disabled-auto-camera.conf &&
  systemctl --user daemon-reload &&
  systemctl --user restart pocket-desk-live-ui.service
```
