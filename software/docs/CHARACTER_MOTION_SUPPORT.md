# 현행 캐릭터·모드별 동작 지원표

기준 소스는 2026-11-25 후보 `399ed74efeb8fbb9904f7b4b06a3c6b39ed81357`입니다.
치이카와·하치와레·우사기 모두 기존 2D, 제작자 원본 ASCII, 기존 GLB 3D를
유지합니다. 세 모드가 공통 입체 모델을 사용하는 구조는 도입하지 않았습니다.

## 상태별 화면

**재사용**은 다른 상태와 같은 원화나 클립을 쓴다는 뜻입니다. **정지**는
지정된 자세를 유지한다는 뜻입니다. **미구현**은 해당 상태 전용 동작이
없어 표에 적힌 소스로 표시된다는 뜻입니다. 표는 애니메이션이 켜져 있고
캐릭터 무대가 표시되는 경우를 기준으로 합니다.

| 캐릭터 · 모드 | 실제 소스 | Idle | Touch / Pet | Listen | Think | Talk (`speak`) | Sleep |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 치이카와 · 2D | `chiikawa/animation.json`과 로컬 PNG·APNG | `standing.png`와 전체 스프라이트 움직임 | 기본 탭·펫은 `happy.png` APNG. `touch`를 직접 고르면 차량 2프레임 | **미구현 → Idle 원화 재사용** | **미구현 → Idle 원화 재사용** | **미구현 → Idle 원화 재사용** | `sleepy.png` APNG |
| 하치와레 · 2D | `hachiware/animation.json`과 로컬 웹 소스 APNG | `web_flower.png` | `web_flap.png` 재사용 | **재사용** `web_flower.png` | **재사용** `web_flower.png` | **재사용** `web_flap.png` | **재사용** `web_flower.png` |
| 우사기 · 2D | `usagi/animation.json`과 로컬 PNG·APNG | `standing.png`와 전체 스프라이트 움직임 | 기본 탭·펫은 `happy.png` APNG. `touch`를 직접 고르면 차량 2프레임 | **미구현 → Idle 원화 재사용** | **미구현 → Idle 원화 재사용** | **미구현 → Idle 원화 재사용** | **미구현 → Idle 원화 재사용** |
| 치이카와 · 원본 ASCII | 제작자 ZIP의 `chiikawa/index.html` 내 그림 데이터와 원본 JS | 원본 14초 루프 | 탭은 원본 Blink 구간 **재사용**. 펫 전용 클립은 **미구현**, Idle 유지 | **정지 P** | **정지 P** | **정지 P** | **정지 P** |
| 하치와레 · 원본 ASCII | 제작자 ZIP의 `hachiware/index.html` 내 그림 데이터와 원본 JS | 원본 14초 루프 | 탭은 원본 Blink 구간 **재사용**. 펫 전용 클립은 **미구현**, Idle 유지 | **정지 P** | **정지 P** | **정지 P** | **정지 P** |
| 우사기 · 원본 ASCII | 제작자 ZIP의 `usagi/index.html` 내 그림 데이터와 원본 JS | 원본 14초 루프 | 탭은 원본 Blink 구간 **재사용**. 펫 전용 클립은 **미구현**, Idle 유지 | **정지 P** | **정지 P** | **정지 P** | **정지 P** |
| 치이카와 · 3D | `chiikawa.glb` · Three.js | `Idle` 루프 | **미구현 → Idle 루프 재사용** | `Listen` 루프 | **미구현 → Idle 루프 재사용** | `Talk` 루프 | `Sleep` 루프 |
| 하치와레 · 3D | `hachiware.glb` · Three.js | `Idle` 루프 | **미구현 → Idle 루프 재사용** | `Listen` 루프 | **미구현 → Idle 루프 재사용** | `Talk` 루프 | `Sleep` 루프 |
| 우사기 · 3D | `usagi.glb` · Three.js | `Idle` 루프 | **미구현 → Idle 루프 재사용** | `Listen` 루프 | **미구현 → Idle 루프 재사용** | `Talk` 루프 | `Sleep` 루프 |

원본 ASCII의 **정지 P**는 각 캐릭터 원본의 정면 완성 자세(프레임 72,
원본 시각 2.4초)입니다. 대화·수면 상태 표시와 오류 안내는 앱 UI가
담당합니다. 원본 Blink 재사용이 끝나고 아직 Touch 상태면 정면 자세를
유지하며 Idle로 돌아오면 원본 루프를 재생합니다. 14초와 420프레임은
원본 타임라인의 길이입니다.

| 오류 상태에서 보이는 캐릭터 | 치이카와 | 하치와레 | 우사기 |
| --- | --- | --- | --- |
| 2D · Idle 재사용 | standing.png | web_flower.png | standing.png |
| 원본 ASCII · 정지 자세 재사용 | 정면 프레임 72 | 정면 프레임 72 | 정면 프레임 72 |
| 3D · Idle 재사용 | Idle 클립 | Idle 클립 | Idle 클립 |

세 모드 모두 오류 이유는 앱의 상태 안내에 표시합니다.

애니메이션을 끄면 2D는 현재 상태의 첫 프레임, 원본 ASCII는 **정지 P**,
3D는 `Idle`의 첫 자세를 표시합니다. 애니메이션이 켜진 2D에서는 같은
원화를 재사용해도 공통 전체 이미지 움직임이 남을 수 있습니다. 3D
`Talk`는 모델에 포함된 반복 클립입니다. [2D 소스 크레딧](../assets/private_characters/SOURCE_CREDITS.json) ·
[원본 ASCII 호스트](ORIGINAL_ASCII_HOST.md) · [3D 클립 규칙](THREE_D_ANIMATION.md)

## 선택 재생과 즐겨찾기

아래는 기본 사설 자산 폴더와 Tk의 원본 ASCII 설정으로
`App.available_motions()`를 확인한 결과입니다. 2D의 매니페스트 항목
수에는 같은 파일을 가리키는 별칭도 포함됩니다.

| 적용 대상 | 앱에서 선택하거나 즐겨찾기로 저장할 수 있는 범위 |
| --- | --- |
| 치이카와 · 2D | 11개. 원본 항목 `happy`, `idle`, `sad`, `sleepy`, `touch`. `motion_drowsy`, `motion_nod`, `motion_peek`, `motion_shy_sway`, `motion_startle`, `motion_tiny_hop`은 Idle 이미지 전체를 움직이는 프리셋. |
| 하치와레 · 2D | 19개. 웹 소스 항목 `dark`, `happy`, `hop`, `idle`, `listen`, `sleep`, `sleepy`, `speak`, `surprised`, `think`, `tilt`, `touch`, `wave`. `blender_idle`, `blender_wave`, `blender_hop`, `blender_listen`, `blender_talk`, `blender_sleep`은 선택용 로컬 APNG. |
| 우사기 · 2D | 11개. 원본 항목 `excited`, `happy`, `idle`, `sad`, `touch`. `motion_cheer`, `motion_dance`, `motion_dash`, `motion_hop`, `motion_peek`, `motion_sway`는 Idle 이미지 전체를 움직이는 프리셋. |
| 세 캐릭터 · 원본 ASCII | **`blink`, `hop`, `turn` 세 개**. 원본의 깜박임(프레임 84–105), 점프(224–249), 회전(132–216) 구간을 한 번 재생하고 Idle에서 원본 루프로 돌아옵니다. 원본에 없는 별도 표정 미리보기는 비활성입니다. |
| 세 캐릭터 · 3D | **`wave`, `hop` 두 개**. 선택한 `Wave`·`Hop`을 한 번 재생한 뒤 `Idle`로 돌아옵니다. `Listen`, `Talk`, `Sleep`은 상태 클립입니다. |

원본 ASCII에서는 **반응 → 즐겨찾기 선택**으로 항목을 고르고
**즐겨찾기 재생**으로 재생합니다. 무대에서 소문자 `f` 키도 같은
동작을 실행합니다. 지원하는 즐겨찾기가 저장되지 않았으면 `blink`를
재생합니다. 무대의 `Shift+Enter` 빠른 조작에는 **즐겨찾기**, **화면 닦기**,
**설정**을 입력할 수 있습니다. [앱 선택 및 빠른 조작 규칙](../pocket_pi/app.py) ·
[Tk 화면 전환](../pocket_pi/display.py)

작은 창에서도 원본 ASCII가 계속 사용되며 상단에 **설정** 버튼이
표시됩니다. 대화 패널이 열리면 옆의 캐릭터 영역에서 재생을 이어갑니다.
로딩 중이나 메뉴·설정 창·화면 닦기가 열린 동안에는 원본을
숨기고 재생을 멈춥니다. 원본을 열지 못한 경우에는 이유를 표시한 뒤
기본 렌더러가 해당 캐릭터를 그립니다. 이 기본 표시는 호환되는 ASCII
캐시를 사용하거나 2D로 돌아갈 수 있습니다.

## 확인 범위

위 표는 후보 코드, 2D 매니페스트, 제작자 원본 타임라인, 세 GLB의 클립
목록을 대조한 결과입니다. 세 캐릭터 각각에서 원본 ASCII의 세 즐겨찾기
저장 및 재생 이벤트에 선택된 동작이 전달되는 것을 앱 API로 확인했습니다. 제작자 원본과 Mac 브라우저 무대의 같은 시점
픽셀 비교 결과는 별도로 기록되어 있습니다. [원본 ASCII 3종 검증](verification/ORIGINAL_ASCII_THREE_20261125.md)

Pi 3종 합성 화면과 제품 무대의 X11 자식 창 확인은 `4c38351` 실기기
기록에 근거합니다. 개인 작업 폴더의 합성 화면은
`pocket-pi-reference-20261125/comparison/three-pi-composited-originals.png`,
검사 데이터는 `three-pi-verification/three-ui-4c38351-6325378-02/result.json`에
있습니다. 표에는 실측 프레임률이나 성능 수치를 포함하지 않았습니다.
[11월 25일 단계별 실기기 검증](verification/STAGE_ACCEPTANCE_20261125.md)

11월 26일 Pi 제품 `3d04abe`에서는 세 원본의 9가지 즐겨찾기 재생, 동일 자세 39쌍, 세 캐릭터의 실제 앱 합성 화면을 검사했습니다. [최종 후보의 Pi 결과](verification/THREE_ORIGINAL_FINAL_20261126.md)

11월 15일의 5종 통합과 초기 GLB 기반 ASCII·캐시 비교는 당시 체크포인트의
이력입니다. [5종 검증 이력](verification/FIVE_CHARACTER_INTEGRATION_20261115.md) ·
[이전 동작 및 자산 표](verification/ACTION_ASSET_INTEGRATED_REVIEW_20261125.md)
