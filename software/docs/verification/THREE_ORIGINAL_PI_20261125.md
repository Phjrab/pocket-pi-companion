# 원본 ASCII 3종의 Raspberry Pi 검증

치이카와·하치와레·우사기는 2D, 제작자 원본 ASCII, 3D에서 선택할 수 있다. 설정에 스핔이 또는 쿠리만쥬가 저장되어 있으면 새 제품을 처음 시작할 때 치이카와를 선택한다. 기존 설치와 사용자 파일은 별도로 보존했다. [모드별 실제 동작 지원표](../CHARACTER_MOTION_SUPPORT.md) · [출처와 원본 대조](ORIGINAL_ASCII_THREE_20261125.md)

### 어떤 버전을 시험했나

| 대상 | 식별자 및 조건 |
|---|---|
| Pi에서 실행한 제품 코드 | `e4fcfeb670b8d8a4a6ad24fc5ae32c3188c54ed5`. 별도 릴리스의 `SOURCE_COMMIT`에 기록 |
| 앱 화면 검사기 | `219178c91dd71962268926eda0b3d64a84cf8e7f`. 위 제품과의 소스 차이는 화면 검사기와 검사기 테스트 2개 파일 |
| 사용자의 이전 설치 | `1855edb41f9e29baa8c1857780a1ceec5916b76b`. 시작 시 설치된 런타임 파일 150개 대조 |
| 기기·화면 | Pi 5 Model B Rev 1.0, RAM 8058 MiB, Debian 13 trixie aarch64, Python 3.13.5, Pillow 12.3.0. 로컬 Wayland 세션과 XWayland, MPI107 HDMI 1280×800, 63.593 Hz |
| 로컬 대화 | llama.cpp b12375, Qwen3-1.7B-Q4_K_M, CPU 스레드 3개, 컨텍스트 2048, 출력 상한 96토큰. GGUF SHA-256 `d2387ca2dbfee2ffabce7120d3770dadca0b293052bc2f0e138fdc940d9bc7b5` |
| 제작자 원본 | 비공개 로컬 ZIP의 SHA-256 `fa2c7ace7fdfc8a1847dfca605a9ff921c4ad04bf343961c49619750394d1809`. 원본 HTML·JavaScript, 출처와 이용조건을 보존 |

### 45회 전환과 30분 연속 사용

Pi에서 합성 입력으로 세 캐릭터와 세 모드를 45회 전환했다. 52.5초 smoke에 이어 **30분 0.01초** 동안 같은 제품 프로세스와 로컬 모델로 대화, 취소, 재요청을 반복했다. 9가지 조합을 모두 거쳤고, 24사이클을 끝냈다. 대화 요청 219건 중 146건은 화면에 답이 표시됐고 73건은 취소됐다. 요청 실패는 0건이었다. [전환 기록](three-original-pi-20261125/switch45.json) · [30분 판정](three-original-pi-20261125/30m-result.json)

| 앱에서 관측한 시간 | 중앙값 | 95번째 백분위 |
|---|---:|---:|
| 전송 후 생각 중 표시 | 0.001초 | 0.002초 |
| 전송 후 완성 답변 표시 | 4.785초 | 7.616초 |
| 취소 후 화면 상태 복구 | 0.088초 | 0.116초 |

시간은 앱 위젯이 표시 상태를 갱신한 시각을 기준으로 했다. 제품은 완성된 답변을 한 번에 표시하므로 모델 단독 스트리밍의 첫 토큰과는 측정 지점이 다르다. 최대 온도는 66.1°C였고 900번의 온도 샘플을 수집했다. 기록된 스로틀 플래그 값은 모두 `0x0`이었다. [응답·온도·CPU·메모리 자료](three-original-pi-20261125/30m-metrics.json)

| 무대 | 대기 | 로컬 모델 응답 생성 중 | 측정 지점 |
|---|---:|---:|---|
| 2D | 80.2 ms | 127.0 ms | 단계별 Tk 이미지 교체 간격 중앙값의 중앙값 |
| ASCII | 초당 8.57회 | 생각 중 앞모습 정지 | Chromium 렌더 완료 통지 |
| 3D | 초당 23.01회 | 초당 13.65회 | Chromium 렌더 완료 통지 |

이 수치는 창 안에서 그린 프레임을 측정한다. HDMI 신호의 63.593 Hz는 모니터 주사율이다. 30분 기록에서 동일 캐릭터·동일 모드의 대기 구간을 짝지어 비교하면 초기 안정화 뒤보다 종료 직전 앱 프로세스의 RSS가 약 19~28 MiB 높았다. 브라우저의 자식 프로세스 RSS 합계에는 공유 페이지가 중복될 수 있다. [조건별 RSS](three-original-pi-20261125/30m-matched-rss.json)

### 초기 실패와 재시험

| 후보 | 관측 | 반영한 수정 |
|---|---|---|
| `4c38351` | 약 205초 뒤 Tk 인터프리터 종료 중 `Tcl_AsyncDelete`로 중단 | 연속 시험이 하나의 Tk 루트를 유지하도록 하고, 실제 앱 재실행은 별도 프로세스로 검사 |
| `8a54203` | 717.8초, 9사이클 뒤 3D 창 생성 중 사라진 X11 창을 조회해 중단 | 임베드 전 창 탐색에서 사라진 자식만 기존 검색 기한 내 재탐색. 임베드 후 창 소실과 소유권 실패는 계속 오류로 처리 |

### 회귀 검사와 재현

Mac에서는 Pi 제품과 같은 소스에서 Python 테스트 336개 중 **335 통과, 1 건너뜀**이었다. 통합 브랜치 `a4d12ee79490edd22ca82af64651afe556d2943a`는 검사기 회귀 사례를 하나 더 포함하며 **336 통과, 1 건너뜀**이었다. 두 번 모두 건너뛴 사례는 Linux X11 창 소실 검사다. 별도 3D Python 테스트 3개 및 JavaScript 테스트 파일 5개도 통과했다. [제품 로그](three-original-pi-20261125/mac-e4fcfeb670b8-verified.log) · [통합 브랜치 로그](three-original-pi-20261125/mac-a4d12ee-complete.log) · [3D Python](three-original-pi-20261125/mac-a4d12ee-3d.log) · [JavaScript](three-original-pi-20261125/mac-a4d12ee-js.log)

Pi 실험은 제품에 포함된 `software/scripts/soak_local_dialogue.py`로 실행했다. 아래 예시는 후보 릴리스의 루트에서 실행한다. 기존 설정과 구분되는 임시 사용자 설정을 만들고, 같은 그래픽 세션에서 로컬 서버와 앱을 시작한다. 결과를 보존하려면 새 출력 디렉터리를 지정한다.

```sh
stage="$HOME/pocket-pi-stage-20261125"
llm="$HOME/pocket-pi-validation-20261114/local-ai"
cd "$stage/releases/e4fcfeb670b8"
"$stage/validation-venv/bin/python" software/scripts/soak_local_dialogue.py \
  --profile 30m --assets software/assets/private_characters \
  --three-d-assets "$stage/three-models" --ascii-cache "$stage/three-ascii-cache" \
  --original-ascii-assets "$stage/three-original" \
  --server "$llm/llama-b12375/llama-server" --model "$llm/Qwen3-1.7B-Q4_K_M.gguf" \
  --output "$stage/evidence/replay-30m-01"
```

보관된 로그의 요청 수, 지연, 최고 온도, 10분 단위 캐릭터·모드별 RSS는 저장소 루트에서 `python3 software/docs/verification/three-original-pi-20261125/read_trial.py 30m`으로 다시 계산할 수 있다. 화면 합성기의 캡처와 로컬 모델의 응답 시간은 각각의 검사에 기록했다.

### 실행과 복귀

Pi 바탕화면의 **Pocket Pi (후보)**가 새 제품을 연다. 설정의 표시 모드에서 2D·ASCII·3D를 고르고 **캐릭터**에서 세 캐릭터를 바꾼다. 후보 앱을 닫고 기존 **Pocket Pi** 아이콘을 열면 이전 설치로 돌아간다. 후보가 사용하는 설정은 `~/pocket-pi-stage-20261125/candidate-touch-settings.json`이고, 후보 릴리스는 같은 경로의 `releases/e4fcfeb670b8` 아래에 있다. [설치·실행 예제](../../README.md#launch-with-original-ascii-optional-3d-and-local-text-chat)

실기기 시험은 로컬 모델과 합성 한국어 질문을 사용했다. ALSA에는 HDMI 재생 장치가 있고 캡처 장치는 없었다. 마이크 녹음, 실제 스피커 음성, 빵판 센서 입력은 미검증이다. 이전 버전에서 받은 손가락 조작 확인은 해당 버전의 기록으로 보존했다. [한국어 대화 품질과 우사기 발화 규칙](THREE_PERSONA_DIALOGUE_20261125.md)
