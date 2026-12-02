# 발표 22–23쪽의 손동작 구현과 검증

2026년 12월 2일 기준 발표본 39쪽과 발표 대본을 소스에 대조했다. 22–23쪽은 정지 사진에서 얻은 손 특징점과 앞으로 구현할 캐릭터 조작을 소개했다. 이번 변경으로 홈의 **손동작** 버튼에서 브라우저 카메라를 켜고 캐릭터를 잡아 옮길 수 있다. 다른 발표 기능에서는 구현 경로가 빠진 사례를 찾지 못했다. 같은 날 Pi 5에 배포한 뒤 Pi의 Chromium에서도 사진 입력으로 잡기·이동·놓기를 확인했다. [Pi 검증과 실행 방법](PI_DEPLOY.md)

## 사용법

1. Pi의 로컬 Chromium 홈에서 **손동작**을 누르고 카메라 권한을 허용한다.
2. 한 손을 펴서 화면에 커서가 나타나면 캐릭터 위로 옮긴다. 엄지와 검지를 모아 잡고 손을 움직인다.
3. 두 손가락을 벌리면 캐릭터가 그 자리에 남는다. 배경과 트리는 제자리에 있다. 손동작을 끄면 카메라가 종료되고 캐릭터는 원래 위치로 돌아간다. [Pi 실행과 카메라 설정](../../20261201/RUNBOOK.md)

## 실제 모델로 통과한 경로

Mac Chromium 151에서 `getUserMedia` 입력만 두 장의 손 사진으로 만든 640×480 비디오 스트림으로 대체했다. 홈의 **손동작** 버튼, 전용 워커, MediaPipe WASM, 모델 파일, 엄지·검지 판정, 원본 캐릭터 렌더러는 앱 코드를 그대로 실행했다. JS와 모델은 모두 Flask의 같은 출처에서 제공한다. 모델은 발표에서 사용한 Hand Landmarker float16 v1과 SHA-256이 동일하다. [런타임·모델 해시](../../../../THIRD_PARTY_NOTICES.md)

| 관측 | 결과 |
|---|---|
| 실제 검출 | 열린 손 및 엄지·검지를 모은 사진에서 각각 손 특징점 21개를 반환했다. |
| 집고 옮기기 | 1280×800 홈에서 치이카와를 잡아 오른쪽 약 131px, 아래 약 21px 옮겼다. |
| 놓기 | 손을 펴고 커서를 왼쪽으로 움직여도 캐릭터의 화면 좌표가 그대로였다. |
| 종료와 네트워크 | 끄면 비디오 트랙이 종료됐다. 오디오는 요청하지 않았다. 모델 요청은 로컬 1건, 외부 및 공부·대화 POST는 0건이었다. |

[실제 모델로 실행한 홈 화면](model-release.png) · [실행 결과 JSON](model-check.json) · [두 화면 크기의 합성 동작 검사와 단계별 캡처](I6_HANDOFF.md)

## 재현 입력

열린 손은 발표 작업 폴더의 `handoff/gesture/open-palm.png`를 사용했다. 집기 사진은 Faceofwiki의 CC0 원본을 Pillow로 640×480에 맞게 축소한 JPEG다. 두 사진의 손목과 손바닥 위치를 맞춘 뒤 움직인다. 물리 카메라의 지연이나 Pi의 프레임 속도를 측정하는 검사는 아니다. [집기 사진과 이용 조건](https://commons.wikimedia.org/wiki/File:OK_Hand_Gesture.jpg)

검증된 원본 캐릭터가 설치된 일회용 로컬 앱에서 실행한다. Playwright와 Chromium이 필요하다.

```sh
python3 -c "from PIL import Image; im=Image.open('OK_Hand_Gesture.jpg'); im.thumbnail((640,480)); im.save('/tmp/ok-small.jpg')"
node software/tests/web_hand_model_browser.cjs http://127.0.0.1:8802 \
  /path/to/open-palm.png /tmp/ok-small.jpg /tmp/pocket-pi-hand-model
```
