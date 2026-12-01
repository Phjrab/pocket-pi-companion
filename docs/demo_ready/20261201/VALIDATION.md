# 12월 시연 준비 검증

2026-12-01 KST · 기준 `159c215066d812282360358cac0a3abf8ee37ac8` · macOS 26.3 arm64 · Python 3.13 · Chromium 151. 원본 ASCII는 기존 검증기로 ZIP과 3종의 해시를 확인했다. 캡처와 앞선 Pi 5 실증은 [발표 인계](presentation_handoff.md)에 있다.

## 기준 커밋 재현

| 검사 | 이번 결과 |
|---|---|
| 웹 Python | `git archive HEAD`를 임시 디렉터리에 푼 뒤 검증된 원작자 ZIP으로 **69개 통과**. |
| 합성 조이스틱 | `raw_x=null, x=null`을 유지한 채 `Y=0, +1, 0, −1`을 입력했을 때 논리 동작 0건. `X=0→+1, Y=0`에서는 `next` 1건. 실제 MCP3008 대신 `Inputs.add`에 합성 샘플을 넣었다. |
| 기준 화면 캡처 | Chromium 151, Mac, `fake`. 발표용 PNG 9장 확보. 전체 브라우저 검사는 1280×800과 800×600의 배경·채팅·공부·겨울 합성을 통과한 뒤 390×700 흐름 중 키보드 높이를 모사한 390×420 공부 패널에서 캐릭터 터치 POST를 8초 안에 관측하지 못했다. 합성 공급자 검사와 카메라·OCR 준비·명시적 요청 경계는 통과했다. |
| 기준 브라우저 제공자 확인 | 기록의 `/v1/responses` 2건은 `FakeStudyHTTP`가 메모리에 저장한 합성 요청이다. fixture가 `HTTPSConnection`을 대체하고 DNS/소켓 연결을 차단했다. 외부 origin 차단 건수, Python 차단 연결 건수와 브라우저 예외는 각각 0이었다. 설치 Chrome으로 전체 흐름을 다시 확인하려던 실행은 자동 검토 승인 단계에서 차단됐다. |

작은 화면 터치 시간 초과는 기준 `159c2150`에서 관찰했다. 발생 지점은 `software/tests/web_integration_browser.cjs`의 `verifyStudyTouch → verifyCharacterTouch`에서 `POST /api/characters/event` 대기다. 검증된 원본 3종, Mac Chromium 151.0.7922.34 및 `fake` 장치가 재현 조건이다. 개선 후보에서 같은 전체 스위트를 다시 실행한 결과는 아래에 있다.

## 개선 후보의 로컬 검사

제품 커밋 `79ede7e1a5b4a6fcc5338858e94512d3d1a78b42`의 앱과 브라우저 검사 파일 96개가 캡처 실행본과 일치했다.

- `test_web*.py` 83개 통과. 합성 입력 소유권·재무장, 센서 관측의 출처·단위·신선도, 캐릭터 원본 라우트와 일반 대화·공부 전송 경계가 포함된다. I6의 부가 검사에서 버튼은 짧게·길게 누른 뒤 해제할 때 각각 논리 이벤트 한 건을 만들고, 화면 epoch가 변경되는 동안 누른 버튼의 해제는 이벤트 0건이었다.

- 개선 후보의 Mac Chromium에서 1280×800과 390×700 두 화면이 통과했다. 합성 Y축으로 원본 3종을 차례로 렌더했고 캐릭터가 바뀐 뒤 남아 있는 기울기를 새 화면에 적용하지 않았다. 긴 누름으로 빠른 메뉴를 열고 방향 입력으로 항목을 골랐다. 집중 시간을 5분에서 6분으로 바꾸고 짧게 눌러 시작·일시정지·재개했다. 길게 눌러 목록으로 나갔다가 집중 시간을 다시 열었을 때 카운트다운이 계속 진행 중이었다. 목록과 홈 복귀도 확인했다. 공부 입력의 합성 한글 조합 중 방향 및 버튼을 보내도 초안이 유지됐다. [두 화면 결과와 대표 캡처](captures/manifest.json)
- 두 화면 모두 공부 미설정 상태에서는 풀이 버튼이 비활성화됐다. 브라우저 내부에서만 공부를 활성화하고 합성 응답을 주입했을 때, 방향 이동과 반복 동안 요청은 0건이었다. 강조된 풀이 버튼을 짧게 누르자 각 화면에서 합성 요청 1건과 답변 표시를 확인했다. 예상 밖 생성 요청, 외부 origin 요청 및 브라우저 예외는 각 0건이었다.
- 제품 커밋의 **기존 전체 브라우저 수용 검사 통과**. Mac Chromium 151에 같은 합성 fixture를 연결했다. 1280×800, 800×600, 390×700의 공부 캐릭터 터치와 키보드 높이를 모사한 390×420·390×254 공부 터치가 모두 HTTP 200이었다. 채팅과 공부 캐릭터 터치 POST는 총 10건, 원본·겨울 배치 조합은 18개였다. 카메라·OCR 후 메모리 내 풀이 전송은 명시적 제출과 후속 질문 각 1건이었다. 브라우저 외부 origin, Python 차단 연결, 브라우저 예외는 각각 0건이었다. [재검사 결과](captures/manifest.json)
- 화면 조작과 도구의 Node 단위 검사 7개 통과. 예전 세대·화면·seq에 속한 입력의 거부, 순환 순서, 숨김 조작 배제, 도구 스크롤, 집중 시간 및 센서 도우미를 포함한다.

## 실제 Pi에서 이어갈 확인

아래는 실기 접속 전 작성한 검증 계획이다. 완료한 항목과 남은 실물 확인은 [12월 1일 Pi 5 실측](PI5_LIVE.md)에 기록했다.

실배선 Y축과 버튼으로 중립·메뉴·타이머·도구 패널을 한 차례 돌리고 두 탭에서 장치 입력을 확인한다. 실제 프로필·샘플 시각을 남겨 LDR/DHT11 관측과 화면 표시를 대조한다. 재시작 후 같은 동선, 카메라·마이크·화면·오디오 실제 출력까지 확인한다. 자세한 동선은 [실행·복구 문서](RUNBOOK.md)에 있다.

## 재현

저장소 루트에서 아래 검사를 실행한다. 첫 검사에 검증된 제작자 ZIP 경로를 지정한다. 브라우저 검사에는 Node가 읽을 수 있는 Playwright와 설치된 Chromium이 필요하다. 브라우저용 앱은 루프백의 비어 있는 포트에서 시작하고 설정 파일과 외부 제공자 자격 증명이 없는 환경을 사용한다.

```sh
POCKET_PI_ORIGINAL_ASCII_ZIP=/path/to/ascii-meokjakgwi-code.zip \
  PYTHONPATH=software python3 -m unittest discover -s software/tests -p 'test_web*.py'

capture_home=$(mktemp -d)
env -i PATH="$PATH" HOME="$capture_home" PYTHONPATH=software \
  python3 -m pocket_pi.web.application --port 43127 --devices fake \
  --originals-root /path/to/verified-originals
```

다른 터미널에서 아래 브라우저 검사를 실행한다. 브라우저에서 외부 origin 및 합성 풀이를 제외한 생성 POST를 차단한다. 합성 풀이 요청과 응답은 브라우저에서 처리한다. 두 뷰포트의 흐름을 통과하면 JSON과 1280×800 대표 캡처를 남긴다.

```sh
node software/tests/web_demo_integration_browser.cjs http://127.0.0.1:43127 /tmp/pocket-pi-demo-captures
```
