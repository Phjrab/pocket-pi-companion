# HDMI 캐릭터 무대와 원본 ASCII 검증

## 기준과 환경

2026-11-25 KST 원격 main은 `b2bf1339b09e96b2cc6ea7061df423c43399d3f5`, 개발 기준은 `feat/auto-ascii-all-characters`의 `ba4abb95a1f48cdd4e29c60cc33519423ed5b8b4`였다. 개발 기준은 main보다 33커밋 앞섰다. GitHub 저장소는 비공개이며 Actions는 수동 실행 전용이다. 검증은 로컬 Mac과 사용자의 Pi에서 진행했다.

Pi는 Raspberry Pi 5 Model B Rev 1.0, aarch64, Debian 13 trixie, Python 3.13.5, labwc Wayland와 XWayland, HDMI-A-2 1280×800 @ 63.593 Hz였다. 사용 가능 RAM 총 8058 MiB, 디스크 여유 45 GiB. QDtech MPI1001 터치 입력과 HDMI 재생 장치 두 개가 열거됐고 ALSA 녹음 장치 목록은 비어 있었다. 마이크·스피커를 통한 실제 음성 왕복과 빵판 센서 측정은 확인하지 않았다. [기기·모델·설정 해시](stage-20261125/pi-before.json)

접속 직후 기존 바로가기는 `/home/pi/pocket-pi-app-3d-20261115`를 가리켰다. `SOURCE_COMMIT`은 `1855edb41f9e29baa8c1857780a1ceec5916b76b`이고 기존 런타임 150개 파일의 SHA-256이 모두 일치했다. 앱·모델 프로세스는 당시 실행 중이지 않았다. 기존 바로가기와 설정 SHA는 기기 기록에 포함했다. 후보별 압축 해제본은 `/home/pi/pocket-pi-stage-20261125/releases/<SHA 앞 12자리>`에 배치하고 소스·설정·2D 자산을 `SHA256SUMS`와 대조했다. 원래 사용자 설정·키·대화 내용을 수집하지 않았다.

## 기준과 GLB 체크포인트

| 대상 | 이번에 직접 확인한 범위 |
|---|---|
| 개발 기준 `ba4abb9` | Python 259개. Mac 252 통과·6 오류·1 건너뜀. Pi 258 통과·1 건너뜀. Mac 오류는 이미 종료한 자식 그룹에 Darwin이 EPERM을 반환하는 경로다. [Mac 로그](stage-20261125/mac-ba4abb9-tests.log) · [Pi 로그](stage-20261125/pi-ba4abb9-tests.log) |
| Pi 앱 기준 화면 | 하치와레, 정지 idle, 2D. 1280×800·960×720·800×600에서 동일 기기·해상도·설정의 앱 창 부분을 캡처했다. [화면 크기](stage-20261125/pi-before-geometry.jsonl) · [기준 HDMI 화면](stage-20261125/before-1280x800.png) |
| `130da22c8e88e1ecc40644b1c4c025b4252dbee9` | 실제 Pi Qwen 모델과 세 모드를 함께 켠 첫 합성 smoke 61.89초, 한 주기 성공. [요약](stage-20261125/pilot-130da22.json) |
| `a1f866b684383e6597bdd390657f569380ed9984` | 사용자가 실제 손가락으로 GLB에서 구운 치이카와 ASCII의 얼굴·귀·발, 터치·회전, 한영 키보드·입력·전송 버튼 위치를 확인했다. GLB 기반 나머지 네 캐릭터 확대는 보류했다. |
| `70d43dcf265fba78287067136faee60d6d63b95f` | Pi의 DejaVu 글꼴로 Pi에서 구운 384/384 RGB 프레임 일치. GLB→문자 렌더 중앙값 87.05 ms, PNG 첫 디코드 3.87 ms, 전체 앱 캐시 프레임 20.52 ms. Mac에서 구운 동일 글꼴 캐시는 384개 중 5개의 결과가 Pi 실시간 생성과 달랐다. [기기 측정](stage-20261125/checkpoint-raster-70d43dc.json) |
| 같은 SHA의 지속 시험 예비 점검 | 우사기의 형식 오류와 전송 버튼 재활성화 전에 누른 합성 입력으로 smoke가 중단됐다. 이 SHA에서 30분 시험은 시작되지 않았다. [원시 결과](stage-20261125/checkpoint-smoke-70d43dc.json) |
| 한국어 대화 | 같은 GGUF의 Mac Tk 독립 평가에서 합성 취소·재요청, 캐릭터별 기억, 자르기·반복·알 수 없는 정보의 오답을 함께 기록했다. [실제 대화와 평가](stage-20261125/dialogue/README.md) |

기존 GLB 기반 치이카와 코드는 `feat/chiikawa-volume-checkpoint-20261125`의 `3b92da8cd945e132613fe1e6f3e0e10e0357cecd`에 보존했다. [GLB 시제품 명세](CHIIKAWA_ASCII_20261125.md) · [이때의 캐릭터×모드 동작표](ACTION_ASSET_INTEGRATED_REVIEW_20261125.md)

## 제작자 배포본

제작자 @miya__dev의 77,203바이트 ZIP SHA-256은 `fa2c7ace7fdfc8a1847dfca605a9ff921c4ad04bf343961c49619750394d1809`이다. 치이카와·하치와레·우사기의 `index.html`이 당일 공개 사이트의 각 HTML과 바이트 단위로 일치했다. 원본 README는 비공식 팬 제작·비상업 목적과 원작자의 캐릭터 권리를 명시한다. 일반 재배포 허가는 확인되지 않았다. 보존본과 ZIP은 개인 기기에 두었다. [제작자 배포 페이지](https://miya-prompts.pages.dev/ascii-chiikawa) · [공식 ZIP](https://miya-prompts.pages.dev/ascii/ascii-meokjakgwi-code.zip)

Pi의 실제 로컬 Chromium 156.0.8078.79에서 원본 치이카와 HTML을 수정 없이 열었다. 라이브 루프가 진행됐고, 원본 캔버스는 1080×1920, 문자 격자는 154×93이었다. 원본의 전체 루프는 420개 export 프레임이며 실제 성능 측정은 별도로 기록한다. 동일 브라우저의 `frame(i)`로 생성·정면·깜박임·옆면·뒷면·점프·착지·팔·루프 경계 10개 시점의 원본 RGBA 해시를 기록했다. [Pi 화면](stage-20261125/original-pi-standalone.png) · [메타데이터](stage-20261125/original-pi-standalone.json) · [이전 GLB와 비교](stage-20261125/original-vs-glb.png)

## 치이카와 원본 ASCII 앱 내 재생

2026-11-25 22:10 KST, 후보 `4042689e9298aafa3fc8cbe5f12c4e568837ba79`를 Pi의 기존 HDMI 그래픽 세션에서 검사했다. 실제 앱 설정으로 치이카와 ASCII를 선택한 뒤 1.42초 만에 첫 프레임이 보였다. Chromium 창의 실제 부모가 Tk 무대였고, 애니메이션이 진행됐다. 대화창을 열면 무대가 숨고 닫으면 다시 나타났다. 자동 검사 8개가 통과했다. 이 버전의 손가락 조작, 로컬 LLM 동시 장시간 운용은 이 검사에서 측정하지 않았다. [1280×800 화면](stage-20261125/chiikawa-pi-app-4042689.png) · [기기 판정과 측정값](stage-20261125/chiikawa-pi-app-4042689.json)

같은 소스의 `software/tests`를 임시 사용자 홈으로 격리하고 제작자 ZIP, 치이카와 GLB, DejaVu Sans Mono 경로를 지정해 실행했다. Mac과 Pi에서 각각 304개 통과, 실패·오류·건너뜀 0개였다. [Mac 로그](stage-20261125/local-4042689-tests.log) · [Pi 로그](stage-20261125/pi-4042689-tests.log)
