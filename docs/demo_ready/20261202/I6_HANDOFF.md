# 12월 2일 브라우저 회귀와 화면 인계

2026-12-02 14:17 KST에 Mac의 헤드리스 Chromium 151, 1280×800에서 캐릭터 표정·전시 캐릭터 조명과 확대된 홈 온습도 글씨가 반영된 앱 소스를 격리해 캡처했다. 장치 상태 응답에 합성 LDR·DHT11 값을 넣었다. 공부 요청과 응답은 브라우저 안에서 합성했다. Pi 하드웨어 측정은 이번 검사 범위 밖이며 외부 공부 API 전송은 0건이었다. [시각·SHA-256·검사 결과](captures/manifest.json)

| 검사 | 확인 결과와 화면 |
|---|---|
| LDR과 트리 | 보정된 상대 밝기 8%, 50%, 92%에서 홈 표시가 어두움·보통·밝음으로 바뀌었다. 3개 상태에서 트리 캔버스의 녹색 채널 평균과 따뜻한 조명 픽셀 수가 일관되게 달라졌다. [어두움](captures/tree-dark.png) · [보통](captures/tree-normal-climate.png) · [밝음](captures/tree-bright.png) |
| 홈 온습도와 만료 | 온도 23.5 °C와 습도 46%가 홈에 표시됐다. 읽기가 13초 된 만료 상태에서는 밝기와 온습도가 대시로 바뀌었고 트리 픽셀과 배경은 값을 받기 전 기본 화면과 일치했다. [신선한 값](captures/tree-normal-climate.png) · [만료 상태](captures/tree-stale-fallback.png) |
| 사진 글자 읽기와 풀이 | 합성 사진을 고르는 동안 생성 요청은 0건이었다. 선택 사항인 사진 글자 읽기는 OCR 1건만 처리하고 텍스트 상자에 내용을 표시했다. 사용자가 풀이를 눌러야 합성 풀이가 1건 발생했다. OCR을 사용할 수 없는 경우에도 사진만 골라 명시적으로 풀이를 요청할 수 있었다. [글자 추출](captures/study-ocr.png) · [OCR 사용 불가](captures/study-without-ocr.png) |
| 같은 문제의 추가 질문 | 답변 아래 추가 질문 안내와 예시가 표시됐다. 입력만 하는 동안 요청은 0건이었다. 보내기를 누르면 브라우저→웹 서버의 합성 요청 1건에 같은 문제 ID와 질문만 실렸다. 제품 서버는 실제 공부 제공자에 후속 요청을 보낼 때 최초 사진과 앞선 답변을 문제 문맥으로 사용한다. [추가 질문과 답변](captures/study-follow-up.png) · [서버의 문제 문맥](../../../software/pocket_pi/web/study.py) |

세 시나리오에서 예상 밖 요청과 페이지 예외는 각각 0건이었다. 캔버스 수치는 브라우저 렌더링 비교용이며 조도값이 아니다.

## 재현

저장소 루트에서 Node가 읽을 수 있는 Playwright와 Chromium, Flask를 실행할 Python을 사용한다. 검증된 원본 캐릭터 폴더를 지정하면 화면에 기존 원본이 표시된다. 기본 명령은 세 시나리오를 모두 실행한다. 출력 경로 뒤에 `environment`, `study`, `study-without-ocr` 중 하나를 붙이면 해당 시나리오를 실행한다.

```sh
PYTHON="$(command -v python3)" POCKET_ORIGINALS_ROOT=/path/to/verified-originals \
  node software/tests/web_environment_study_browser.cjs /tmp/pocket-pi-dec2
```
