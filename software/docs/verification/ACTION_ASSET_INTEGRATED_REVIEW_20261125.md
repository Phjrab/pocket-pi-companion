# 캐릭터·표시 모드별 동작 통합 검토 (2026-11-25 KST)

독립 검토 SHA는 `a1f866b684383e6597bdd390657f569380ed9984` (`feat/character-stage-integration-20261125`)다. A5 원본 `6300515333258aa03e7eac0333f2a3746e397320`의 캐시 읽기·생성·볼륨 렌더링·2D 렌더링 파일을 통합 `398d881`과 바이트 대조했다. 네 파일이 동일하고, 후보에는 ASCII 캐시 기반 선택 목록을 적용한 `a1f866b`가 포함된다. 전후 비교는 [보존된 11월 25일 기준표](ACTION_ASSET_BASELINE_20261125.md)를 참조한다.

- **D 전용** – 해당 동작에 배정된 고유 이미지·시퀀스·클립.
- **A 공유/대체** – 같은 시퀀스를 공유하거나 기존 표정·클립·절차 이동으로 표현한다. `A/S`의 원본 아트는 정지 이미지이며 렌더러가 위치를 움직인다.
- **S 정지** – 자산 자체의 고유 디코딩 프레임이 하나다.
- **F 폴백** – 전용 동작 대신 다른 클립이나 다른 표시 모드로 그린다.
- **U 미지원** – 해당 모드에서 즐겨찾기로 선택할 수 없거나 해당 캐릭터의 요청을 지원하지 않는다. 예를 들어 3D `Listen`은 대화 상태로는 재생되지만 즐겨찾기 후보에는 들어가지 않는다.
- **V 미검증** – 이 SHA의 실제 Pi 화면·터치·센서·오디오 및 장기 안정성은 이 독립 검토에서 미검증이다. 아래는 실제 로컬 자산·캐시, 소스 경로 및 테스트 기준이다.

표는 유효한 기본·볼륨 ASCII 캐시와 다섯 GLB를 사용할 수 있고 애니메이션이 켜진 경우다. `pet`·`doubletap`·`longpress`는 idle에서 시작하는 대표 입력이며, `sleep`은 자동 휴식 플래그가 설정된 경우다. 어두워짐은 별도 `dark` 이벤트다. `talk`는 음성 경로의 `speak` 상태를 뜻하며 텍스트 대화 완료는 idle로 돌아간다. 2D는 기본 표현, ASCII는 컷마다 우선순위에 따라 실제 조회된 캐시, 3D는 제품 어댑터가 요청한 클립이다.

- **2D.** 매니페스트 상태 46개, 디코딩 고유 시퀀스 31개(움직임 27·정지 4), 절차 이동 18개다. 2D 자산은 기준과 Git에서 동일하다. 원본 파일명·프레임·시간은 기준표의 각 캐릭터 행에 있다. Hachiware의 `sleepy`는 `web_flower` 재사용이며, 별도 `blender_sleep`은 선택 가능한 렌더 클립이다. Kurimanju의 자동 휴식은 `web_happy` idle 폴백이다.
- **ASCII.** `V3`는 치이카와 GLB를 16 FPS로 변환한 캐시다. 여섯 리그 클립과 별도로 `Blink`는 Idle에 눈 깜빡임 모프를 적용하고 `Turn`은 Idle을 재생하며 시점을 돌린다. 나머지 네 캐릭터와 치이카와 `sad`는 기본 2D 변환 캐시를 사용한다. 감정 → mood → idle 각 단계에서 치이카와는 볼륨 캐시를 먼저 조회하고 같은 키의 기본 캐시를 뒤따라 조회한다. 볼륨 인덱스가 없으면 기본 캐시의 대응 키와 idle이 사용되며 볼륨 전용 선택 항목은 사라진다. 캐시에서 그릴 수 있는 항목이 없으면 `ASCII unavailable / 2D` 안내와 함께 2D로 그린다. 2D·ASCII 청소는 아래 별도 표를 따른다. 선택 목록은 캐시 파일 존재를 검사하고 실제 디코딩 실패는 조회 시 폴백으로 처리한다.
- **3D.** 모든 제공 GLB는 `Idle`, `Listen`, `Talk`, `Sleep`, `Wave`, `Hop`을 갖는다. 일반 터치나 감정 값만으로 Wave·Hop을 요청하지 않는다. 두 클립은 `selected_motion`과 유효한 발생 ID로 한 번 시작하고 종료 후 Idle로 돌아간다. 180ms 전환, 취소, 누락된 비 Idle 클립의 Idle 폴백, Idle 누락 시 오류 경로가 있다. 준비 중·청소 중·Tk 조작 시트가 열릴 때는 2D를 그리며, 시작 또는 런타임 오류는 모드를 2D로 저장한다. 애니메이션 끄기는 3D Idle 시간 0이며 2D/ASCII는 선택된 표현의 시간 0이다. 3D 제품에 `Think`, `Error`, `Blink`, `Turn` 전용 클립은 없다.

`emotion_demo`는 `happy → surprised → calm → sleepy → curious` 순이다. 2D/ASCII는 해당 표정 키와 mood/idle 폴백을 이용한다. Chiikawa의 ASCII에서 앞의 네 키는 각각 V3 Wave·Hop·Idle·Sleep이고 `curious`는 V3 Idle 폴백이다. 3D의 데모 감정은 명시적 Wave/Hop 선택이 아니므로 idle 상태에서는 다섯 단계 모두 Idle을 유지한다. 선택 가능한 전체 키는 아래 즐겨찾기 표에 나열했다.

| 명시적 청소 동작 | 캐릭터 | 2D | ASCII | 3D |
| --- | --- | --- | --- | --- |
| 청소 요청 (`Shift+Enter` 또는 음성 인식) | speaki | D `cleaning` | F 2D `cleaning` | F 2D `cleaning` |
| 청소 요청 | 나머지 4명 | U | U | U |
| 설정의 화면 닦기 | speaki | D `cleaning` + 청소 안내 | F 2D `cleaning` + 안내 | F 2D `cleaning` + 안내 |
| 설정의 화면 닦기 | 나머지 4명 | F 2D idle + 청소 안내 | F 2D idle + 안내 | F 2D idle + 안내 |

## 날짜별 검증과 발견 사항

**2026-11-15 KST.** 당시 2D·3D 통합에 대한 Pi Python 회귀 256/256, 실제 3D·로컬 LLM·키보드 133/133, 단축키·합성 21초 지연 101/101이다. 133은 실제 로컬 모델 질의를 포함하고 101의 지연은 합성 HTTP 응답이다. 당시 별도 물리 사용자 확인이 기록되었으며 초기 39개 smoke는 임베딩 증거에서 제외됐다. [당시 앱 통합 보고](APP_3D_SWITCH_20261115.md)

**2026-11-25 KST.** 독립 로컬 검증에서 2D 원본을 디코딩하고, 기본 ASCII 46개 상태와 볼륨 20개 키의 인덱스·프레임 조회를 확인했다. 다섯 GLB의 SHA-256은 11월 15일 배포 목록과 일치했다. 아래 V3 숫자는 Menlo로 직접 생성한 특정 캐시 기준이며 다른 폰트는 고유 PNG 수가 다를 수 있다. 실제 GLB·폰트를 지정한 Python 테스트 58개와 Node 애니메이션·진단·단축키 테스트 3개가 모두 통과했다. 2D·ASCII·3D Pi 계측, 장치 연결 및 물리 수용 결과는 A0 검증 범위다. [모델 해시](app-3d-20261115/deployed-model-hashes.json) · [A5 별도 실험](CHIIKAWA_ASCII_20261125.md) · [A7 3D 경로 검증](../THREE_D_ANIMATION.md)

**P2 즐겨찾기 저장 충돌.** 치이카와의 2D 즐겨찾기를 `idle`로 시작해서 ASCII에서 `blink`를 선택한 뒤 2D로 돌아오면 2D 즐겨찾기 저장값도 `blink`로 바뀐다. 2D 선택 목록에는 `blink`가 없어서 즐겨찾기 재생은 `idle`로 폴백하지만 설정에는 `blink`가 남는다. 원인은 두 모드가 같은 `favorites` 슬롯을 공유하는 데 있다. 표시 모드별 선택을 따로 보관하거나 공통으로 유효한 항목만 공유하는 회귀 방지가 필요하다. [App 즐겨찾기 저장·재생](../../pocket_pi/app.py)

## 재현

검토 SHA의 체크아웃에서 아래 명령을 실행한다. 두 캐시를 같은 임시 디렉터리에 생성하면 기본 캐시와 볼륨 캐시의 두 인덱스를 함께 읽는다. 실제 모드별 항목은 `App.available_motions()`, 3D 클립 요청은 `visual_snapshot()`, ASCII 프레임은 `AsciiCache.sample()`에서 확인했다.

```sh
scratch=$(mktemp -d)
unzip -p "$HOME/Downloads/pocket_companions_volume_v3_five.zip" chiikawa.glb > "$scratch/chiikawa.glb"
font='/System/Library/Fonts/Menlo.ttc'
PYTHONPATH=software python3 -m pocket_pi.ascii_prepare \
  --assets software/assets/private_characters --output "$scratch/cache" --font "$font"
PYTHONPATH=software python3 -m pocket_pi.ascii_prepare \
  --chiikawa-glb "$scratch/chiikawa.glb" --output "$scratch/cache" --font "$font"
PYTHONPATH=software python3 software/scripts/check_chiikawa_ascii.py \
  --model "$scratch/chiikawa.glb" --cache "$scratch/cache" --font "$font" --output "$scratch/evidence"
PYTHONPATH=software:software/tests POCKET_PI_TEST_CHIIKAWA_GLB="$scratch/chiikawa.glb" \
  POCKET_PI_TEST_ASCII_FONT="$font" python3 -m unittest test_ascii_cache test_ascii_volume \
  test_visual_switch test_hdmi_native test_voice_motion test_breadboard_safety test_persona_validation
PYTHONPATH=software AUDIT_CACHE="$scratch/cache" python3 - <<'PY'
import os
from types import SimpleNamespace
from pocket_pi.app import App
from pocket_pi.render import Renderer
from pocket_pi.state import CHARACTERS
r = Renderer('software/assets/private_characters', ascii_cache=os.environ['AUDIT_CACHE'])
for character in CHARACTERS:
    for mode in ('2d', 'ascii', '3d'):
        print(character, mode, App.available_motions(SimpleNamespace(renderer=r), character, mode))
PY
```

## 캐릭터별 지원표

### usagi

| semantic_action | mood/emotion | 2D | ASCII | 3D |
| --- | --- | --- | --- | --- |
| idle | `idle/neutral` | D/S `idle` | D/S `idle` | D `Idle` |
| pet | `idle/happy` | A `happy` | A `happy` | F `Idle` |
| listen | `listen/neutral` | F/S `idle` | F/S `idle` | D `Listen` |
| think | `think/neutral` | F/S `idle` | F/S `idle` | F `Idle` |
| talk | `speak/neutral` | F/S `idle` | F/S `idle` | D `Talk` |
| sleep | `idle/sleepy` | F/S `idle` | F/S `idle` | D `Sleep` |
| error | `error/neutral` | F/S `idle` | F/S `idle` | F `Idle` |
| tap | `touch/happy` | A `happy` | A `happy` | F `Idle` |
| doubletap | `idle/excited` | A `excited` | A `excited` | F `Idle` |
| longpress | `idle/calm` | F/S `idle` | F/S `idle` | F `Idle` |
| tilt | `tilt/surprised` | F/S `idle` | F/S `idle` | F `Idle` |
| dark | `dark/sleepy` | F/S `idle` | F/S `idle` | F `Idle` |

| 즐겨찾기 선택 키 | 2D | ASCII | 3D |
| --- | --- | --- | --- |
| `excited` | D `excited` | D `excited` | U |
| `happy` | D `happy` | D `happy` | U |
| `hop` | U | U | D `Hop` 1회 |
| `idle` | D/S `idle` | D/S `idle` | U |
| `motion_cheer`, `motion_dance`, `motion_dash`, `motion_hop`, `motion_peek`, `motion_sway` | A `idle` + 이동 | A/S 원본 `idle` ASCII + 이동 | U |
| `sad` | D `sad` | D `sad` | U |
| `touch` | D `touch` | D `touch` | U |
| `wave` | U | U | D `Wave` 1회 |

### chiikawa

| semantic_action | mood/emotion | 2D | ASCII | 3D |
| --- | --- | --- | --- | --- |
| idle | `idle/neutral` | D/S `idle` | D V3 `Idle` | D `Idle` |
| pet | `idle/happy` | A `happy` | A V3 `Wave` | F `Idle` |
| listen | `listen/neutral` | F/S `idle` | D V3 `Listen` | D `Listen` |
| think | `think/neutral` | F/S `idle` | A V3 `Listen` | F `Idle` |
| talk | `speak/neutral` | F/S `idle` | D V3 `Talk` | D `Talk` |
| sleep | `idle/sleepy` | D `sleepy` | D V3 `Sleep` | D `Sleep` |
| error | `error/neutral` | F/S `idle` | F V3 `Idle` | F `Idle` |
| tap | `touch/happy` | A `happy` | A V3 `Wave` | F `Idle` |
| doubletap | `idle/surprised` | F/S `idle` | A V3 `Hop` | F `Idle` |
| longpress | `idle/calm` | F/S `idle` | A V3 `Idle` | F `Idle` |
| tilt | `tilt/surprised` | F/S `idle` | A V3 `Hop` | F `Idle` |
| dark | `dark/sleepy` | D `sleepy` | A V3 `Sleep` | F `Idle` |

| 즐겨찾기 선택 키 | 2D | ASCII | 3D |
| --- | --- | --- | --- |
| `blink` | U | D V3 `Blink` | U |
| `calm` | U | A V3 `Idle` | U |
| `dark` | U | A V3 `Sleep` | U |
| `happy` | D `happy` | A V3 `Wave` | U |
| `hop` | U | D V3 `Hop` | D `Hop` 1회 |
| `idle` | D/S `idle` | D V3 `Idle` | U |
| `listen` | U | D V3 `Listen` | U |
| `motion_drowsy` | A `idle` + 이동 | A V3 `Sleep` | U |
| `motion_nod`, `motion_shy_sway` | A `idle` + 이동 | A V3 `Listen` | U |
| `motion_peek` | A `idle` + 이동 | A V3 `Turn` | U |
| `motion_startle`, `motion_tiny_hop` | A `idle` + 이동 | A V3 `Hop` | U |
| `sad` | D `sad` | D `sad` | U |
| `sleepy` | D `sleepy` | D V3 `Sleep` | U |
| `speak` | U | D V3 `Talk` | U |
| `surprised`, `tilt` | U | A V3 `Hop` | U |
| `think` | U | A V3 `Listen` | U |
| `touch` | D `touch` | D V3 `Wave` | U |
| `turn` | U | D V3 `Turn` | U |
| `wave` | U | U | D `Wave` 1회 |

### speaki

| semantic_action | mood/emotion | 2D | ASCII | 3D |
| --- | --- | --- | --- | --- |
| idle | `idle/neutral` | D/S `idle` | D/S `idle` | D `Idle` |
| pet | `idle/touched` | A `touched` | A `touched` | F `Idle` |
| listen | `listen/neutral` | F/S `idle` | F/S `idle` | D `Listen` |
| think | `think/neutral` | F/S `idle` | F/S `idle` | F `Idle` |
| talk | `speak/neutral` | D `speak` | D `speak` | D `Talk` |
| sleep | `idle/sleepy` | F/S `idle` | F/S `idle` | D `Sleep` |
| error | `error/neutral` | F/S `idle` | F/S `idle` | F `Idle` |
| tap | `touch/happy` | A `happy` | A `happy` | F `Idle` |
| doubletap | `idle/excited` | A `excited` | A `excited` | F `Idle` |
| longpress | `idle/calm` | A `calm` | A `calm` | F `Idle` |
| tilt | `tilt/surprised` | D `surprised` | D `surprised` | F `Idle` |
| dark | `dark/sleepy` | F/S `idle` | F/S `idle` | F `Idle` |

| 즐겨찾기 선택 키 | 2D | ASCII | 3D |
| --- | --- | --- | --- |
| `calm` | D `calm` | D `calm` | U |
| `cleaning` | D `cleaning` | U | U |
| `curious` | D `curious` | D `curious` | U |
| `excited` | D `excited` | D `excited` | U |
| `happy` | D `happy` | D `happy` | U |
| `hop` | U | U | D `Hop` 1회 |
| `idle` | D/S `idle` | D/S `idle` | U |
| `motion_check`, `motion_greeting`, `motion_patrol`, `motion_proud`, `motion_ready`, `motion_rest` | A `idle` + 이동 | A/S 원본 `idle` ASCII + 이동 | U |
| `speak` | D `speak` | D `speak` | U |
| `surprised` | D `surprised` | D `surprised` | U |
| `touch` | D/S `touch` | D/S `touch` | U |
| `touched` | D `touched` | D `touched` | U |
| `wave` | U | U | D `Wave` 1회 |

### hachiware

| semantic_action | mood/emotion | 2D | ASCII | 3D |
| --- | --- | --- | --- | --- |
| idle | `idle/neutral` | D `idle` | D `idle` | D `Idle` |
| pet | `idle/happy` | A `happy` | A `happy` | F `Idle` |
| listen | `listen/neutral` | A `listen` | A `listen` | D `Listen` |
| think | `think/neutral` | A `think` | A `think` | F `Idle` |
| talk | `speak/neutral` | A `speak` | A `speak` | D `Talk` |
| sleep | `idle/sleepy` | A `sleepy` | A `sleepy` | D `Sleep` |
| error | `error/neutral` | F `idle` | F `idle` | F `Idle` |
| tap | `touch/happy` | A `happy` | A `happy` | F `Idle` |
| doubletap | `idle/wave` | A `wave` | A `wave` | F `Idle` |
| longpress | `idle/listen` | A `listen` | A `listen` | F `Idle` |
| tilt | `tilt/surprised` | A `surprised` | A `surprised` | F `Idle` |
| dark | `dark/sleepy` | A `sleepy` | A `sleepy` | F `Idle` |

| 즐겨찾기 선택 키 | 2D | ASCII | 3D |
| --- | --- | --- | --- |
| `blender_hop` | D `blender_hop` | D `blender_hop` | U |
| `blender_idle` | D `blender_idle` | D `blender_idle` | U |
| `blender_listen` | D `blender_listen` | D `blender_listen` | U |
| `blender_sleep` | D `blender_sleep` | D `blender_sleep` | U |
| `blender_talk` | D `blender_talk` | D `blender_talk` | U |
| `blender_wave` | D `blender_wave` | D `blender_wave` | U |
| `dark`, `listen`, `sleep`, `sleepy`, `think` | A `idle` | A `idle` | U |
| `happy`, `speak`, `touch` | A `wave` | A `wave` | U |
| `hop` | D `hop` | D `hop` | D `Hop` 1회 |
| `idle` | D `idle` | D `idle` | U |
| `surprised`, `tilt` | A `hop` | A `hop` | U |
| `wave` | D `wave` | D `wave` | D `Wave` 1회 |

### kurimanju

| semantic_action | mood/emotion | 2D | ASCII | 3D |
| --- | --- | --- | --- | --- |
| idle | `idle/neutral` | D `idle` | D `idle` | D `Idle` |
| pet | `idle/happy` | A `happy` | A `happy` | F `Idle` |
| listen | `listen/neutral` | A `listen` | A `listen` | D `Listen` |
| think | `think/neutral` | A `think` | A `think` | F `Idle` |
| talk | `speak/neutral` | A `speak` | A `speak` | D `Talk` |
| sleep | `idle/sleepy` | F `idle` | F `idle` | D `Sleep` |
| error | `error/neutral` | F `idle` | F `idle` | F `Idle` |
| tap | `touch/wave` | A `wave` | A `wave` | F `Idle` |
| doubletap | `idle/happy` | A `happy` | A `happy` | F `Idle` |
| longpress | `idle/listen` | A `listen` | A `listen` | F `Idle` |
| tilt | `tilt/surprised` | F `idle` | F `idle` | F `Idle` |
| dark | `dark/sleepy` | F `idle` | F `idle` | F `Idle` |

| 즐겨찾기 선택 키 | 2D | ASCII | 3D |
| --- | --- | --- | --- |
| `happy`, `listen`, `think` | A `idle` | A `idle` | U |
| `hop` | U | U | D `Hop` 1회 |
| `idle` | D `idle` | D `idle` | U |
| `speak` | A `touch` | A `touch` | U |
| `touch` | D `touch` | D `touch` | U |
| `wave` | A `touch` | A `touch` | D `Wave` 1회 |

### 실제 선택 목록 수

| 캐릭터 | 2D | ASCII | 3D |
| --- | --- | --- | --- |
| usagi | 11 | 11 | 2 |
| chiikawa | 11 | 21 | 2 |
| speaki | 16 | 15 | 2 |
| hachiware | 19 | 19 | 2 |
| kurimanju | 7 | 7 | 2 |
| 합계 | 64 | 73 | 10 |

V3 전용 인덱스 키 20 | 클립 8 | 프레임 참조 384 | 고유 PNG 253
