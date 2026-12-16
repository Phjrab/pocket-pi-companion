# 원본 3종 · Raspberry Pi 메모리 수정 후보

치이카와·하치와레·우사기의 제작자 원본 ASCII, 2D와 3D, 한국어 로컬 대화를 실제 Pi 5의 1280×800 HDMI 세션에서 검사했다. 앱 바탕화면 아이콘은 **Pocket Pi (후보)**다. 원본 ZIP·촬영물은 개인 기기에 보관한다. [기기 사양·기존 설치·복귀 방법](THREE_ORIGINAL_PI_20261125.md) · [공통 터치 화면 규격](../HDMI_TOUCH_UI_20261125.md) · [캐릭터별 동작과 재사용 자세](../CHARACTER_MOTION_SUPPORT.md)

| 구분 | 소스 |
|---|---|
| 현재 바탕화면 후보 | `04fb1ab725f8cdd49af24f56bde22e2c7aab64f8`, Pi 릴리스 디렉터리 `~/pocket-pi-stage-20261125/releases/04fb1ab725f8`. 입력기 복구가 포함된 실행기, 실제 바탕화면 실행·입력·전체 회귀 확인 |
| 30분·2시간 실측 제품 | `3d04abe7d26379b4950c0d5f46993cdb784e747b`, Pi 릴리스 디렉터리 `~/pocket-pi-stage-20261125/releases/3d04abe7d263` |
| 통합 검사기 | `edccf168e3b93bb1a79cf0d424ec2881159f680a`. Pi 제품과 앱·설정·자산 동일. 손상 캐시, 모델 종료 사유 및 XWayland가 관리하는 실제 앱 창의 검사를 추가 |
| 비교 기준 | `e4fcfeb670b8d8a4a6ad24fc5ae32c3188c54ed5`. 별도 릴리스에서 같은 원본·모델·기기로 30분과 2시간 운용 |
| 모델 | 로컬 Qwen3-1.7B-Q4_K_M, llama.cpp b12375, CPU 스레드 3개, 컨텍스트 2048, 앱 출력 상한 96토큰 |

### 같은 기기·모델에서의 30분 비교

각 실행마다 앱 프로세스를 한 번 열고 세 캐릭터·세 모드의 9개 조합을 순회했다. 각 조합에서 초기 3~13분과 마지막 10분에 속한 대기 샘플들의 RSS 중앙값을 비교했다.

| 30분 기록 | 기준 `e4fcfeb` | 수정 `3d04abe` |
|---|---:|---:|
| 완성 답변 / 취소 / 요청 실패 | 146 / 73 / 0 | 157 / 78 / 0 |
| 완성 사이클 | 24 | 26 |
| 모드·캐릭터별 앱 RSS 증가분의 중앙값 | +22.83 MiB | +2.77 MiB |
| 9개 조합의 RSS 증가 범위 | +19.05~28.41 MiB | +0.20~7.11 MiB |
| 완성 답변 표시 p50 / p95 | 4.785 / 7.616초 | 3.751 / 6.672초 |
| 취소 상태 표시 p50 / p95 | 0.088 / 0.116초 | 0.082 / 0.112초 |
| 최고 온도 / 스로틀 플래그 | 66.1°C / `0x0` | 65.0°C / `0x0` |

수정본은 종료한 무대의 HTTP 자산과 X11 콜백 참조를 더 일찍 해제한다. 두 수정을 함께 시험했으므로 표는 두 변경을 포함한 결과다. 대화 시간은 모델이 생성한 문장 길이와 프롬프트 캐시의 영향도 받는다. [기준 RSS](three-original-pi-20261125/30m-matched-rss.json) · [수정 RSS](three-original-pi-memory-20261126/30m-matched-rss.json) · [수정 응답·자원·그리기 간격](three-original-pi-memory-20261126/30m-metrics.json)

### 수정 후보 2시간 연속 운용

2026년 11월 26일 04:30 KST까지 한 제품 프로세스와 Pi의 로컬 모델로 **7200.010초, 110사이클**을 완료했다. 아홉 캐릭터·모드 조합에서 998건을 처리했다. 완성 답변 665건, 취소 333건, 실패 0건이었다. 3600번의 자원 샘플에서 최고 온도는 64.45°C, 스로틀 플래그는 모두 `0x0`이었다. [2시간 판정](three-original-pi-memory-20261126/2h-result.json) · [측정 분포](three-original-pi-memory-20261126/2h-metrics.json)

| 사용자 동작에서 위젯 상태까지 | 중앙값 | p95 | 최댓값 |
|---|---:|---:|---:|
| 전송 → 생각 중 표시 | 0.001초 | 0.004초 | 0.009초 |
| 전송 → 완성 답변 표시 | 3.468초 | 4.719초 | 9.242초 |
| 취소 → 화면 상태 복구 | 0.060초 | 0.131초 | 0.147초 |

| 모드 | 대기 | 로컬 모델 생성 중 | 측정 방식 |
|---|---:|---:|---|
| 2D | 85.63 ms | 135.53 ms | 단계별 Tk 이미지 교체 간격 중앙값의 중앙값 |
| 원본 ASCII | 8.58회/초 | 정면 자세 유지 | Chromium 렌더 완료 |
| 3D | 22.95회/초 | 13.19회/초 | Chromium 렌더 완료 |

같은 캐릭터·모드의 대기 구간을 비교한 앱 RSS 증가분은 +0.84~7.20 MiB, 아홉 조합의 중앙값은 +3.91 MiB였다. 마지막 10분의 조합별 앱 RSS 중앙값은 71.88~78.92 MiB였다. 3D 대기 중 앱 CPU 중앙값은 3.5%, Chromium 트리는 15.0%였다. 3D에서 모델이 답을 생성하는 동일 단계에 속한 자원 샘플 6개에서 모델 CPU 중앙값은 297.4%, RSS는 약 2.55 GiB였다. 이때의 렌더 완료율은 52개 브라우저 측정 구간에서 계산했다. CPU 100%는 논리 코어 하나에 해당한다. 브라우저 프로세스들의 RSS 합계에는 공유 페이지가 중복될 수 있다. [짝지은 RSS](three-original-pi-memory-20261126/2h-matched-rss.json) · [원시 이벤트](three-original-pi-memory-20261126/2h-events.jsonl.gz) · [원시 자원 측정](three-original-pi-memory-20261126/2h-resources.jsonl.gz)

저장소 루트에서 아래 명령으로 응답 수, 지연, 온도와 10분 구간별 RSS를 재계산할 수 있다.

```sh
python3 software/docs/verification/three-original-pi-20261125/read_trial.py 2h \
  --folder software/docs/verification/three-original-pi-memory-20261126
```

### 실제 모델의 출력 한도

수정 후보의 첫 smoke에서 치이카와 답변 한 건이 96토큰에 도달했다. 앱은 12.96초에 오류로 마무리했고 답변 위젯에는 잘린 텍스트가 표시되지 않았다. 뒤이은 취소와 재요청은 정상 처리됐다. 같은 모델·프롬프트·제한으로 재실행한 smoke는 53.27초, 실패 0건이었다. 일반 대화에서 출력 한도 도달은 여전히 가능하다. 실제 모델 스트리밍 측정은 고정 합성 질문을 모델에 직접 보내며, 앱의 우사기 문법은 사용하지 않는다. [최초 실패 기록](three-original-pi-memory-20261126/smoke-first-failed-result.json) · [최초 요청별 증거](three-original-pi-memory-20261126/smoke-first-failed-events.jsonl.gz)

같은 제품 코드의 Mac Tk 앱을 로컬 Qwen에 연결해 고정 질문과 취소 17건을 별도로 실행했다. 답변 14건이 화면에 표시됐다. 치이카와와 하치와레의 일반 질문 한 건씩은 출력 한도에서 거절됐고 해당 캐릭터 기억은 각각 0건으로 유지됐다. 취소 한 건에서도 기억이 보존됐다. 세 캐릭터는 각자에만 알려 준 책갈피를 다음 대화에서 각각 회상했다. [개별 한국어 질문·답변과 취소 기록](three-original-pi-memory-20261126/mac-product-dialogue.json)

### 회귀 검사

Mac에서 Pi 제품 소스를 그대로 실행한 Python 테스트는 **339 통과, Linux X11 전용 1개 건너뜀**이었다. 중간 검사기 `0687ad7`에서는 **346 통과, 1개 건너뜀**이었고, 실제 Pi에서 관측한 창 계층을 추가로 검증하는 `edccf16`에서는 **347 통과, 1개 건너뜀**이었다. 세 실행 모두 실패·오류 0개였다. [Pi 제품 소스의 Mac 로그](three-original-pi-20261125/mac-3d04abe7d263-complete.log) · [중간 검사기](three-original-pi-memory-20261126/mac-0687ad769f53-complete.log) · [통합 Mac 로그](three-original-pi-memory-20261126/mac-edccf168e3b9-complete.log)

Pi에서는 같은 제품 회귀 검사 **340/340**, 통합 검사기 **348/348**, 별도 3D Python 검사 **3/3**이 통과했다. 손상된 캐시·원본 누락, 브라우저 시작 실패, 로컬 서버 부재·시간 초과와 취소 후 재요청 등은 각 회귀 로그의 개별 사례에서 확인할 수 있다. [제품](three-original-pi-memory-20261126/pi-python-regression.log) · [통합 검사기](three-original-pi-memory-20261126/pi-python-integrated.log) · [3D](three-original-pi-memory-20261126/pi-python-3d.log)

### 화면과 입력

| 항목 | Pi에서 확인한 범위 |
|---|---|
| 캐릭터 무대 | 세 캐릭터에서 제작자 원본과 어댑터를 동일 브라우저·동일 자세 13개씩 비교했다. 39쌍 모두 PNG 해시와 픽셀이 일치했다. 실제 앱에서 별도로 촬영한 세 캐릭터·전체화면·정지 자세 5장도 소스와 대조했다. [39쌍](three-original-pi-memory-20261126/pi-same-frame.json) · [제품 UI 검사](three-original-pi-memory-20261126/ui-result.json) |
| 즐겨찾기와 전환 | 세 캐릭터의 깜박임·점프·회전 9개 조합 모두 제품 창에서 확인했다. 듣기·생각·말하기·수면은 원본 ASCII에서 같은 정면 자세를 쓴다. 하치와레 2D 웹 클립에는 원래 배경이 보인다. [모드별 동작과 대체 자세](../CHARACTER_MOTION_SUPPORT.md) |
| 화면 크기 | 같은 Pi와 하치와레 2D 대기 자세로 비교했다. 무대는 1280×800에서 908×580 → 1232×596, 960×720에서 588×500 → 912×516으로 바뀌었다. 800×600에서는 이전의 전체 캔버스 800×600을 768×396 무대와 네 개의 주 조작으로 나눴다. [새 후보 창·무대 실측](three-original-pi-memory-20261126/pi-layouts.jsonl) |
| 동영상 | 치이카와 원본 루프 경계와 캐릭터 메뉴를 HDMI 합성기에서 1280×800, 18.92초·106프레임으로 촬영했다. 하치와레로 전환하는 도중 포커스가 바뀐 프레임은 제외했다. 하치와레의 최종 모습은 별도 정지 촬영에서 확인했다. [동영상 측정 기록](three-original-pi-memory-20261126/film-result.json) |
| 바탕화면 | 후보 아이콘으로 세 번 실행했다. 창이 열리기까지 4.65~4.67초가 걸렸고, 캐릭터·표시 모드·애니메이션 설정이 유지됐다. 앱 종료 후 해당 프로세스와 로컬 모델이 정리됐다. 기존 아이콘 두 개와 기존 설정 파일의 해시를 전후 대조했다. [실행별 기록](three-original-pi-memory-20261126/restarts-result.json) |
| 한글·영문 | 기존 IBus가 꺼진 상태에서 합성 입력이 영문으로 들어가는 현상을 재현했다. 실제 IBus와 Squeekboard를 띄워 제품 대화 입력란에 `안녕하세요 hello`를 조합했고 한/영 표시, 입력란과 전송 버튼, 키보드를 닫은 뒤 무대 복귀를 확인했다. 시험은 임시 대화창에서 XTest로 입력했고 메시지를 전송하지 않았다. [초기 실패](three-original-pi-memory-20261126/ime-initial-result.json) · [조합 성공](three-original-pi-memory-20261126/ime-result.json) |
| 실제 음성·빵판 | HDMI 재생 장치는 열거됐다. 캡처 장치는 없었고 실제 스피커 청취와 센서 신호는 미검증이다. |

일괄 제품 UI 검사에는 통과 414개와 미검증 2개가 기록됐다. 검사기가 두 장 이상의 원본 일치 영상 프레임을 확보하지 못했고, 그 검사 자체에서는 전체 원본 픽셀 대조와 숨김 중 브라우저 카운터를 판정하지 않는다. 위의 원본 대조와 HDMI 영상은 독립 실행 결과다. 화면 파일은 사용자의 개인 작업 폴더 `pocket-pi-reference-20261125/three-pi-verification`에 있으며 `panels-3d04abe7d263`에는 해상도별 전후 비교와 세 캐릭터의 화면이 있다. 저장소에는 판정과 파일 해시를 보관했다. [개별 판정](three-original-pi-memory-20261126/pi-steps.json) · [촬영물 해시](three-original-pi-memory-20261126/private-capture-sha256.json)

로컬 모델을 직접 스트리밍한 세 질문에서 첫 텍스트는 1.55~3.76초, 생성 속도는 10.19~10.30토큰/초였다. 하치와레와 우사기는 정상 종료했고 치이카와 한 건은 96토큰에서 잘려 검사기가 미완으로 판정했다. 제품 앱은 완성된 답을 한 번에 표시한다. [모델 직접 측정](three-original-pi-memory-20261126/model-stream.json)

치이카와의 원본 브라우저와 캔버스를 유지한 별도 Pi 검사에서 무대 대기 카운터는 11→24로 증가했다. 설정 메뉴와 대화창을 열면 X11 창이 숨겨지고 브라우저가 각각 0.853초와 0.575초 후 숨김을 보고했다. 이 전달 구간에서 각각 6회와 4회 더 그렸다. 그 뒤 1.51초간 카운터는 각각 31과 55에 고정됐고, 창을 닫으면 그리기가 재개됐다. 애니메이션을 끄면 원본 72번 자세를 유지하며 1.60초간 87회에서 멈췄다. 최초 두 검사에서 포착한 숨김 전달 지연도 함께 보존했다. [제품 카운터 기록](three-original-pi-memory-20261126/hidden-counter.json) · [첫 검사](three-original-pi-memory-20261126/hidden-counter-initial.json) · [두 번째 검사](three-original-pi-memory-20261126/hidden-counter-v2.json)

### 최종 바탕화면 후보와 한글 입력기

최종 후보 `04fb1ab`와 2시간 시험 제품 `3d04abe`의 앱·설정·포함 자산 파일 75개를 배포 후 SHA-256으로 대조했다. 모두 같았고, 외부 원본·GLB·모델 서버·GGUF·캐시 인덱스 식별자도 일치했다. 두 버전 사이에는 데스크톱 설치기·실행기와 검사용 스크립트·테스트 변경이 있다. 장시간 측정은 `3d04abe`에서 수행했다. [배포별 파일 차이](three-original-pi-memory-20261126/final-runtime-comparison.json) · [최종 자산·모델 명세](three-original-pi-memory-20261126/final-release-identifiers.json)

첫 실행기에서는 기존 시작 항목의 파일 모드 때문에 IBus를 되살리지 못했다. 다음 실행기는 XIM을 시작했지만 한국어 엔진이 선택되지 않았다. 최종 실행기는 사용자가 기존 Pocket Pi 한글 설정을 선택했던 경우 배포본에 포함된 패널을 시작한다. 기존 설정이 한글 엔진 하나를 지정하고 새로 띄운 입력기에 활성 엔진이 없을 때 한글을 복구한다. [첫 실패](three-original-pi-memory-20261126/desktop-cold-310b97a.json) · [두 번째 실패](three-original-pi-memory-20261126/desktop-cold-55e12ac.json)

IBus와 XIM이 모두 꺼져 있던 Pi에서 최종 후보 아이콘으로 실행하자 4.964초에 제품 창이 표시됐고, 그때와 10초 후 모두 XIM과 `hangul` 엔진을 확인했다. 실제 화면 키보드와 제품 대화 입력란에서는 합성 키로 `안녕하세요 hello`가 조합됐다. 입력기가 이미 있는 상태에서 같은 아이콘을 다시 열었을 때는 4.739초에 창이 표시됐고 같은 입력기 PID와 엔진이 유지됐다. 기존 아이콘과 설정의 SHA-256도 일치했다. 이번 최종 후보의 실제 손가락 검수는 사용자에게 요청했고 현재 확인 대기다. [입력기 복구](three-original-pi-memory-20261126/desktop-cold-final.json) · [한영 조합](three-original-pi-memory-20261126/ime-final.json) · [재실행](three-original-pi-memory-20261126/desktop-final-icon.json)

최종 소스의 전체 Python 회귀는 **Pi 362개 통과**, **Mac 361개 통과·Linux 전용 1개 건너뜀**이었다. 실패·오류는 양쪽 모두 0건이다. 별도 Mac 3D Python 검사 3개와 브라우저 JavaScript 검사 파일 5개도 통과했다. 예전 이미지 누락 실패는 이 후보와 시험 자산에서 재현되지 않았다. [Pi 로그](three-original-pi-memory-20261126/pi-final-regression.log) · [Mac 로그](three-original-pi-memory-20261126/mac-04fb1ab725f8-regression.log) · [3D와 브라우저](three-original-pi-memory-20261126/mac-04fb1ab-web-and-3d.log)

Pi의 후보 설정은 `~/pocket-pi-stage-20261125/candidate-touch-settings.json`이다. 이전 버전을 쓰려면 후보를 닫고 바탕화면의 기존 **Pocket Pi**를 연다. 증거 파일은 Pi의 `~/pocket-pi-stage-20261125/evidence`에 있다. 장시간 실측은 `three-2h-3d04abe7d263-01`, 최종 실행·입력은 `desktop-04fb1ab725f8-01`에 보관했다. 이 실행들은 로컬 모델만 사용했다. 자동 CI는 수동 실행 설정으로 유지했다.

### 역할과 검토

같은 프로젝트의 기존 역할 채팅을 재사용했다. A0가 실기기 접근·배포·연속 운용을 맡고 각 작업 채팅은 분리된 작업본에서 구현하거나 검토했다.

| 역할 | 수행한 일 | 작업 요청에 지정한 설정 |
|---|---|---|
| A0 | 원격 계보·자산 식별, 통합, Pi 측정·화면 확인과 복귀 경로 | 기존 오케스트레이터 세션 |
| A2 | HDMI 화면·터치 구조, 반복 전환 시 X11 콜백 수명, 기존 한글 입력기 복구 | GPT-6.2 Sol · high, Pi에서 입력기 복구 실패 재현 후 GPT-6.2 Astra · high |
| A5 | 제작자 원본 3종, 소스 대조·크롭·루프 | GPT-6.2 Sol · xhigh |
| A7 | 브라우저 임베드·3D, 사라진 X11 창의 재탐색 | GPT-6.2 Sol · high, X11 재현 오류에서 GPT-6.2 Astra · high |
| A6 | 로컬 대화·음성, HTTP 자산 수명, 스트리밍 완료 구분 | GPT-6.2 Sol · high~xhigh |
| A8 | 독립 동작·픽셀·회귀 검사, 실제 창의 소유권 확인 | GPT-6.2 Sol · high, Pi 포커스 재현 오류에서 GPT-6.2 Astra · high |

모델과 강도는 역할 배정에 사용한 도구 요청 기준이다. 역할 채팅 조회 결과에는 실행 백엔드와 추론 강도를 독립 확인하는 필드가 없었다.
