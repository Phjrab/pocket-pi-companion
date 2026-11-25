# 캐릭터별 동작·자산 기준표 (2026-11-25 KST)

기준은 `origin/feat/auto-ascii-all-characters`의 `ba4abb95a1f48cdd4e29c60cc33519423ed5b8b4`이다. 표는 이 버전의 상태 전달, 표시 모드별 선택 로직, 저장소 2D 자산, 임시로 생성한 ASCII 캐시, 사용자 제공 3D ZIP을 대조한 결과다. `semantic_action`은 검토용 이름이다. 이 버전에는 해당 이름의 제품 레지스트리가 없다.

- **D dedicated** – 해당 키의 독립 자산/시퀀스 또는 해당 동작을 직접 표현하는 3D 클립.
- **A alias** – 공유 소스, 다른 표정·클립에 연결된 대체 동작, 또는 기존 그림에 적용하는 스프라이트 이동. 2D에서 같은 프레임·시간을 공유하는 키는 매니페스트에 처음 나오는 키를 기준으로 묶었다.
- **S static** – 디코딩 결과의 고유 프레임이 하나. 2D 렌더러는 정지 그림에도 위치 흔들림을 줄 수 있다. `D/S`, `F/S`는 그 소스가 정지 이미지라는 뜻이다.
- **F fallback** – 해당 동작 자료가 없어 다른 상태를 표시하거나, 해당 모드에서 다른 모드로 임시 전환.
- **U unsupported** – 해당 모드의 즐겨찾기 선택 목록에 없거나 해당 캐릭터가 그 동작 요청을 지원하지 않음. 예를 들어 3D `listen`은 대화 상태에서는 재생되지만 즐겨찾기에서는 고를 수 없다.
- **V unverified** – 증거가 없는 실행 조건. 이 검토에서 새로 실행한 Mac/Pi 화면, 물리 터치, 3D 변형이나 하드웨어 성능 측정은 없다. 아래 근거 범위에서 자산과 선택 규칙을 확인했다.

¹ ASCII 열은 이 조사에서 만든 유효한 캐시가 있는 경우다. 제품은 기본 경로 `~/.cache/pocket-pi/.ascii-cache` 또는 `--ascii-cache`의 캐시를 읽으며, 이 Mac의 기본 경로는 없었다. 선택 순서는 감정 → mood → idle이다. 선택한 키의 인덱스나 프레임이 없거나 손상되면 그 키를 건너뛰어 다른 ASCII 상태를 찾지 않고, 2D로 그리며 `ASCII unavailable / 2D`를 표시한다. 설정은 ASCII로 남는다. 절차 모션 18개는 목록에 그대로 보이지만 변환 대상에 없어 보통 정지 idle ASCII로 표시된다. 현재 mood에 대응하는 캐시 항목이 있으면 그 항목이 idle보다 먼저 선택된다. 스핔이의 청소 프레임도 변환은 됐지만, 제품은 청소 중 ASCII 조회를 우회해 원래 2D 자산을 그린다.

² 3D 열은 검토된 자산 루트를 지정하고 Chromium/X11 또는 XWayland 임베딩이 준비된 경우의 클립 선택이다. 현 검토에서 3D 재생·임베딩·전체 모션 품질은 **V**다. 모델·vendor는 제품 저장소에 포함되지 않는다. 3D 준비 중에는 2D를 표시하고, 실행 실패 시 2D 표시 설정을 저장한다. 청소 및 작은 창의 설정 메뉴에서는 자식 창을 일시 숨긴다. 3D는 `Sleep` → `Listen` → `Talk` → `Wave`/`Hop` → `Idle` 순으로 결정한다. `think`는 현재 `Idle`로 렌더링하며 FPS 상한만 낮아진다. `error`에도 전용 클립이 없다. 3D 즐겨찾기는 캐릭터당 `wave`/`hop` 두 개로 총 10개다.

표의 일반 동작은 애니메이션 켜짐과 충돌 없는 대표 입력 기준이다. `pet`, `doubletap`, `longpress`는 idle에서 시작한다고 가정했다. `sleep`은 자동 휴식에서 `sleeping=True`와 `sleepy`가 적용되는 경우이며 `dark`는 조도 이벤트라 3D `Sleep`을 켜지 않는다. `talk`는 실제 `Mood.SPEAK`로, 텍스트 대화의 완료 상태는 idle이다. 오류 캐릭터 아트의 폴백과 자막·오류 표시 여부는 별개다. 애니메이션이 꺼지면 2D와 ASCII는 선택 상태의 시간 0, 3D는 `Idle`의 시간 0이다. 반응 우선순위·쿨다운은 신규 동작 진입을 제한할 수 있다.

즐겨찾기 표는 실제 `App.available_motions()`의 목록이다. 2D/ASCII에는 같은 64개 키가 있고 각 키를 고를 때는 `Mood.IDLE`의 반응 경로를 기준으로 보고했다. 2D/ASCII는 같은 즐겨찾기 설정을 쓴다. 즐겨찾기가 유효하지 않으면 2D/ASCII는 `idle`(가능 시), 3D는 `wave`를 기본 재생한다. `emotion_demo`는 모든 캐릭터에서 `happy`, `surprised`, `calm`, `sleepy`, `curious`를 순환하며 각 모드의 위 선택 규칙으로 해석된다. 일반 설정과 캐릭터 선택은 그 자체로 독립 클립을 요청하지 않는다.

## 2026-11-15 증거의 날짜와 범위

[당시 통합 보고](APP_3D_SWITCH_20261115.md)와 인접 원본에서 다음을 확인했다. 모두 2026-11-15 KST의 2D·3D 앱 전환 검증이다. `ba4abb9`의 ASCII 모드, 이번 기준표의 모든 동작 또는 이후 통합 후보를 검증한 결과로 합산하지 않는다.

| 당시 수치 | 원본에서 확인한 범위 |
| --- | --- |
| 256/256 | Pi 전체 Python 테스트, 8.660초, 실패·오류·건너뜀 0. [Pi 로그](app-3d-20261115/pi-final-tests.txt) |
| 133/133 | `full-1`의 앱에 내장된 3D, 실제 로컬 LLM 5명 합성 질의, 키보드·취소·복귀 등의 개별 확인 항목. [결과 JSON](app-3d-20261115/full-1/result.json) |
| 101/101 | `final-shortcuts-deadline`의 단축키·창 상태·복구와 합성 21초 HTTP 응답 테스트. 이 결과 파일의 실제 LLM 응답 행은 0개다. [결과 JSON](app-3d-20261115/final-shortcuts-deadline/result.json) |

물리 전환·터치·캐릭터 변경·한영 입력·바탕화면 재실행은 별도 사용자 확인으로 기록됐다. 초기 smoke 39개는 실제 Chromium 창이 캔버스 밖에 남아 임베딩 성공 근거에서 제외됐다. [배포 및 사용자 확인 기록](app-3d-20261115/deployment.json)

## 재현

아래 명령은 저장소 루트에서 실행한다. Pillow, NumPy와 로컬 모노스페이스 폰트가 필요하다. 검사 스크립트는 2D 런타임 디코더로 축소·합성된 RGBA 프레임을 읽고, 크기·픽셀 해시(움직이는 시퀀스는 재생 순서와 지연 포함) 기준으로 캐릭터 내 중복을 묶는다. 같은 그림이 여러 시퀀스에 쓰여도 전체 시퀀스가 다르면 각각 센다. 31개 중 4개는 정지 자산이며, 절차 이동 18개는 별도의 원본 클립으로 세지 않는다. ASCII는 자산 해시와 각 프레임 중간 시점에서 실제 540×540 PNG 조회를 확인한다. GLB는 ZIP에서 읽어 당시 배포 해시와 비교하고 JSON의 애니메이션 항목·채널 수를 검사한다. ZIP의 코드는 실행하지 않는다. [검사 스크립트](audit_action_baseline_20261125.py)

```sh
cache=$(mktemp -d)
PYTHONPATH=software python3 -m pocket_pi.ascii_prepare \
  --assets software/assets/private_characters --output "$cache" \
  --font '/System/Library/Fonts/Menlo.ttc'
PYTHONPATH=software python3 software/docs/verification/audit_action_baseline_20261125.py \
  --glb-zip "$HOME/Downloads/pocket_companions_volume_v3_five.zip" --ascii-cache "$cache"
PYTHONPATH=software:software/tests python3 -m unittest \
  test_ascii_cache test_visual_switch test_hachiware test_kurimanju test_motions \
  test_cleaning_asset test_voice_motion
```

Mac에서 기존 테스트 40개 중 39개가 통과했고, DejaVu Sans Mono 경로가 필요한 ASCII fixture 1개는 건너뛰었다. Menlo로 만든 실제 자산 캐시는 아래 검사에서 별도로 검증했다. 3D 애니메이션 정지·진단·단축키용 기존 Node 테스트도 각각 통과했다. ASCII 생성 프레임과 사적 ZIP은 커밋에 포함하지 않았다.

- `pocket_companions_volume_v3_five.zip` SHA-256 `de37f2e740422928b418bf5271f9d3211d56a0d6144c68818f920c29c1f5fc4d`. GLB 5개 모두 당시 배포 해시와 일치한다. [모델 해시](app-3d-20261115/deployed-model-hashes.json)
- `kurimanju-2d-patch-20261114.zip` SHA-256 `653cfb47d646a7648c121154325ab0a47ff0e67dd1b06948d8977d595058f191`. `software/` 항목 12개 중 8개가 이 기준과 바이트 일치한다. 차이는 `hdmi_ui.py`, `render.py`, 중복 배치된 두 `personas.json`이고, 아래 2D 자산 인벤토리는 현재 체크아웃 매니페스트와 파일 기준이다.

## 생성 표

### 매니페스트와 디코딩 자산

| 캐릭터 | 상태 키 | 고유 자산/시퀀스 | 움직이는 시퀀스 | 정지 이미지 | 2D·ASCII 선택 항목 |
| --- | --- | --- | --- | --- | --- |
| usagi | 5 | 5 | 4 | 1 | 11 |
| chiikawa | 5 | 5 | 4 | 1 | 11 |
| speaki | 10 | 10 | 8 | 2 | 16 |
| hachiware | 19 | 9 | 9 | 0 | 19 |
| kurimanju | 7 | 2 | 2 | 0 | 7 |
| 합계 | 46 | 31 | 27 | 4 | 64 |

### GLB 애니메이션 이름과 채널 수

| 캐릭터 | ZIP 내부 클립 (채널 수) |
| --- | --- |
| usagi | Hop (28), Idle (28), Listen (28), Sleep (28), Talk (28), Wave (28) |
| chiikawa | Hop (28), Idle (28), Listen (28), Sleep (28), Talk (28), Wave (28) |
| speaki | Hop (28), Idle (28), Listen (28), Sleep (28), Talk (28), Wave (28) |
| hachiware | Hop (28), Idle (28), Listen (28), Sleep (28), Talk (28), Wave (28) |
| kurimanju | Hop (28), Idle (28), Listen (28), Sleep (28), Talk (28), Wave (28) |

### 청소 액션의 모드 전환

| semantic_action | 캐릭터 | 2D | ASCII | 3D |
| --- | --- | --- | --- | --- |
| `cleaning_intent` | speaki | D `cleaning` | F 2D `cleaning` | F 2D `cleaning` |
| `cleaning_intent` | 나머지 4명 | U | U | U |
| `screen_clean` | speaki | D `cleaning` + 청소 안내 | F 2D `cleaning` + 안내 | F 2D `cleaning` + 안내 |
| `screen_clean` | 나머지 4명 | F 2D idle + 청소 안내 | F 2D idle + 안내 | F 2D idle + 안내 |

### usagi

| semantic_action | 기준 mood/emotion | 2D | ASCII¹ | 3D² |
| --- | --- | --- | --- | --- |
| idle | `idle/neutral` | D/S `idle` | D/S `idle` | D `Idle` |
| pet | `idle/happy` | A `happy` | A `happy` | A `Wave` |
| listen | `listen/neutral` | F/S `idle` | F/S `idle` | D `Listen` |
| think | `think/neutral` | F/S `idle` | F/S `idle` | F `Idle` |
| talk | `speak/neutral` | F/S `idle` | F/S `idle` | D `Talk` |
| sleep | `idle/sleepy` | F/S `idle` | F/S `idle` | D `Sleep` |
| error | `error/neutral` | F/S `idle` | F/S `idle` | F `Idle` |
| tap | `touch/happy` | A `happy` | A `happy` | A `Wave` |
| doubletap | `idle/excited` | A `excited` | A `excited` | A `Hop` |
| longpress | `idle/calm` | F/S `idle` | F/S `idle` | F `Idle` |
| tilt | `tilt/surprised` | F/S `idle` | F/S `idle` | A `Hop` |
| dark | `dark/sleepy` | F/S `idle` | F/S `idle` | F `Idle` |

| 즐겨찾기 선택 액션 | 2D 소스 | ASCII¹ | 3D² |
| --- | --- | --- | --- |
| `idle` | S `standing.png` | S `idle` 변환 | U |
| `touch` | D `car-0.png`, `car-1.png` (2/2 프레임, 500 ms) | D `touch` 변환 | U |
| `happy` | D `happy.png` (18/18 프레임, 1800 ms) | D `happy` 변환 | U |
| `sad` | D `sad.png` (64/65 프레임, 2160 ms) | D `sad` 변환 | U |
| `excited` | D `excited.png` (31/34 프레임, 3400 ms) | D `excited` 변환 | U |
| `motion_cheer`, `motion_dance`, `motion_dash`, `motion_hop`, `motion_peek`, `motion_sway` | A `idle` + 스프라이트 이동 | F/S `idle` (이동 없음) | U |
| `hop` | U | U | D `Hop` |
| `wave` | U | U | D `Wave` |

### chiikawa

| semantic_action | 기준 mood/emotion | 2D | ASCII¹ | 3D² |
| --- | --- | --- | --- | --- |
| idle | `idle/neutral` | D/S `idle` | D/S `idle` | D `Idle` |
| pet | `idle/happy` | A `happy` | A `happy` | A `Wave` |
| listen | `listen/neutral` | F/S `idle` | F/S `idle` | D `Listen` |
| think | `think/neutral` | F/S `idle` | F/S `idle` | F `Idle` |
| talk | `speak/neutral` | F/S `idle` | F/S `idle` | D `Talk` |
| sleep | `idle/sleepy` | D `sleepy` | D `sleepy` | D `Sleep` |
| error | `error/neutral` | F/S `idle` | F/S `idle` | F `Idle` |
| tap | `touch/happy` | A `happy` | A `happy` | A `Wave` |
| doubletap | `idle/surprised` | F/S `idle` | F/S `idle` | A `Hop` |
| longpress | `idle/calm` | F/S `idle` | F/S `idle` | F `Idle` |
| tilt | `tilt/surprised` | F/S `idle` | F/S `idle` | A `Hop` |
| dark | `dark/sleepy` | D `sleepy` | D `sleepy` | F `Idle` |

| 즐겨찾기 선택 액션 | 2D 소스 | ASCII¹ | 3D² |
| --- | --- | --- | --- |
| `idle` | S `standing.png` | S `idle` 변환 | U |
| `touch` | D `car-0.png`, `car-1.png` (2/2 프레임, 500 ms) | D `touch` 변환 | U |
| `sad` | D `sad.png` (78/84 프레임, 3360 ms) | D `sad` 변환 | U |
| `happy` | D `happy.png` (29/31 프레임, 1860 ms) | D `happy` 변환 | U |
| `sleepy` | D `sleepy.png` (181/181 프레임, 6180 ms) | D `sleepy` 변환 | U |
| `motion_drowsy`, `motion_nod`, `motion_peek`, `motion_shy_sway`, `motion_startle`, `motion_tiny_hop` | A `idle` + 스프라이트 이동 | F/S `idle` (이동 없음) | U |
| `hop` | U | U | D `Hop` |
| `wave` | U | U | D `Wave` |

### speaki

| semantic_action | 기준 mood/emotion | 2D | ASCII¹ | 3D² |
| --- | --- | --- | --- | --- |
| idle | `idle/neutral` | D/S `idle` | D/S `idle` | D `Idle` |
| pet | `idle/touched` | A `touched` | A `touched` | A `Wave` |
| listen | `listen/neutral` | F/S `idle` | F/S `idle` | D `Listen` |
| think | `think/neutral` | F/S `idle` | F/S `idle` | F `Idle` |
| talk | `speak/neutral` | D `speak` | D `speak` | D `Talk` |
| sleep | `idle/sleepy` | F/S `idle` | F/S `idle` | D `Sleep` |
| error | `error/neutral` | F/S `idle` | F/S `idle` | F `Idle` |
| tap | `touch/happy` | A `happy` | A `happy` | A `Wave` |
| doubletap | `idle/excited` | A `excited` | A `excited` | A `Hop` |
| longpress | `idle/calm` | A `calm` | A `calm` | F `Idle` |
| tilt | `tilt/surprised` | D `surprised` | D `surprised` | A `Hop` |
| dark | `dark/sleepy` | F/S `idle` | F/S `idle` | F `Idle` |

| 즐겨찾기 선택 액션 | 2D 소스 | ASCII¹ | 3D² |
| --- | --- | --- | --- |
| `idle` | S `original-1.png` | S `idle` 변환 | U |
| `touch` | S `original-2.png` | S `touch` 변환 | U |
| `speak` | D `original-1.png`, `original-2.png` (2/2 프레임, 1200 ms) | D `speak` 변환 | U |
| `curious` | D `curious.png` (31/31 프레임, 1030 ms) | D `curious` 변환 | U |
| `surprised` | D `surprised.png` (51/51 프레임, 1710 ms) | D `surprised` 변환 | U |
| `happy` | D `happy.png` (52/52 프레임, 1730 ms) | D `happy` 변환 | U |
| `calm` | D `calm.png` (106/106 프레임, 3530 ms) | D `calm` 변환 | U |
| `touched` | D `touched.png` (55/55 프레임, 1830 ms) | D `touched` 변환 | U |
| `excited` | D `excited.png` (105/105 프레임, 3500 ms) | D `excited` 변환 | U |
| `cleaning` | D `cleaning.png` (78/87 프레임, 2910 ms) | F `cleaning` 2D 임시 표시 | U |
| `motion_check`, `motion_greeting`, `motion_patrol`, `motion_proud`, `motion_ready`, `motion_rest` | A `idle` + 스프라이트 이동 | F/S `idle` (이동 없음) | U |
| `hop` | U | U | D `Hop` |
| `wave` | U | U | D `Wave` |

### hachiware

| semantic_action | 기준 mood/emotion | 2D | ASCII¹ | 3D² |
| --- | --- | --- | --- | --- |
| idle | `idle/neutral` | D `idle` | D `idle` | D `Idle` |
| pet | `idle/happy` | A `happy` | A `happy` | A `Wave` |
| listen | `listen/neutral` | A `listen` | A `listen` | D `Listen` |
| think | `think/neutral` | A `think` | A `think` | F `Idle` |
| talk | `speak/neutral` | A `speak` | A `speak` | D `Talk` |
| sleep | `idle/sleepy` | A `sleepy` | A `sleepy` | D `Sleep` |
| error | `error/neutral` | F `idle` | F `idle` | F `Idle` |
| tap | `touch/happy` | A `happy` | A `happy` | A `Wave` |
| doubletap | `idle/wave` | A `wave` | A `wave` | A `Wave` |
| longpress | `idle/listen` | A `listen` | A `listen` | F `Idle` |
| tilt | `tilt/surprised` | A `surprised` | A `surprised` | A `Hop` |
| dark | `dark/sleepy` | A `sleepy` | A `sleepy` | F `Idle` |

| 즐겨찾기 선택 액션 | 2D 소스 | ASCII¹ | 3D² |
| --- | --- | --- | --- |
| `idle`, `listen`, `think`, `sleep`, `sleepy`, `dark` | D `web_flower.png` (9/9 프레임, 1170 ms) / 이후 키 A | D/A `idle` 변환 | U |
| `wave`, `speak`, `happy`, `touch` | D `web_flap.png` (20/20 프레임, 2000 ms) / 이후 키 A | D/A `wave` 변환 | D `Wave` (`wave`만) / 나머지 U |
| `hop`, `surprised`, `tilt` | D `web_bounce.png` (14/14 프레임, 700 ms) / 이후 키 A | D/A `hop` 변환 | D `Hop` (`hop`만) / 나머지 U |
| `blender_idle` | D `idle.png` (8/12 프레임, 3000 ms) | D `blender_idle` 변환 | U |
| `blender_wave` | D `wave.png` (8/12 프레임, 3000 ms) | D `blender_wave` 변환 | U |
| `blender_hop` | D `hop.png` (12/12 프레임, 3000 ms) | D `blender_hop` 변환 | U |
| `blender_listen` | D `listen.png` (8/12 프레임, 3000 ms) | D `blender_listen` 변환 | U |
| `blender_talk` | D `talk.png` (8/12 프레임, 3000 ms) | D `blender_talk` 변환 | U |
| `blender_sleep` | D `sleep.png` (7/12 프레임, 3000 ms) | D `blender_sleep` 변환 | U |

### kurimanju

| semantic_action | 기준 mood/emotion | 2D | ASCII¹ | 3D² |
| --- | --- | --- | --- | --- |
| idle | `idle/neutral` | D `idle` | D `idle` | D `Idle` |
| pet | `idle/happy` | A `happy` | A `happy` | A `Wave` |
| listen | `listen/neutral` | A `listen` | A `listen` | D `Listen` |
| think | `think/neutral` | A `think` | A `think` | F `Idle` |
| talk | `speak/neutral` | A `speak` | A `speak` | D `Talk` |
| sleep | `idle/sleepy` | F `idle` | F `idle` | D `Sleep` |
| error | `error/neutral` | F `idle` | F `idle` | F `Idle` |
| tap | `touch/wave` | A `wave` | A `wave` | A `Wave` |
| doubletap | `idle/happy` | A `happy` | A `happy` | A `Wave` |
| longpress | `idle/listen` | A `listen` | A `listen` | F `Idle` |
| tilt | `tilt/surprised` | F `idle` | F `idle` | A `Hop` |
| dark | `dark/sleepy` | F `idle` | F `idle` | F `Idle` |

| 즐겨찾기 선택 액션 | 2D 소스 | ASCII¹ | 3D² |
| --- | --- | --- | --- |
| `idle`, `happy`, `listen`, `think` | D `web_happy.png` (23/23 프레임, 2300 ms) / 이후 키 A | D/A `idle` 변환 | U |
| `touch`, `wave`, `speak` | D `web_wave.png` (46/46 프레임, 2330 ms) / 이후 키 A | D/A `touch` 변환 | D `Wave` (`wave`만) / 나머지 U |
| `hop` | U | U | D `Hop` |

ASCII 실사에서 46개 상태, 31개 인덱스 클립, 1094개 생성 PNG를 확인했다. 폰트 SHA-256은 `dc256e0b39c2a6fec947129d421fef41b8b429f58f9b6e5d1b148c87f775c1f6`이다.
