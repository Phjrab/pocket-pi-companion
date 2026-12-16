# 3D 통합 계획 및 Volume v3 오프라인 조사

> 아래 단계별 상태는 당시 조사 기록이다. 이후 제품 2D/3D 전환과 Pi 검증은
> [앱 통합 보고서](verification/APP_3D_SWITCH_20261115.md)를 기준으로 확인한다.

기준일: 2026-11-15 (Asia/Seoul). 담당 A7 (최초 배정 A4; 작업 브랜치명은 유지). 코드 기준 `97794e2acaa57a2834e5766aeb635b483f6732e2` (`origin/feat/kurimanju-2d-20261115`). 이 변경은 계획 문서와 읽기 전용 검사 도구이며, 제품의 2D 기본 실행 경로나 설정을 바꾸지 않는다.

## 1. 증거 상태와 범위

최초 배정 시 최신 5캐릭터 ZIP에 접근하지 못했다. 그 시점의 리깅·표정·클립 설명은 사용자 전달사항일 뿐 검증되지 않았다. 이후 A0가 전달한 `/Users/hajoonpark/Downloads/pocket_companions_volume_v3_five.zip`에 접근하여 아래 구조 검사를 수행했다. 따라서 현재 차단 사유는 ZIP 부재가 아니라 **실제 재생 QA, 앱 통합, 권리 조건, Pi 측정의 미완료**다. ZIP 내부 `validation.json`, `roundtrip_validation.json`, `metrics.json`은 공급자가 작성한 보고서로 취급하며 독립 실행 결과로 대체하지 않는다.

- ZIP SHA-256: `de37f2e740422928b418bf5271f9d3211d56a0d6144c68818f920c29c1f5fc4d`
- 28개 항목, 비압축 합계 39,115,602 bytes. 추출 전 절대경로, `..`, 역슬래시 경로, 심볼릭 링크, 항목/총 크기를 검사했다. 별도 `/private/tmp/a4-volume-v3-inspection`에 추출했다. 원본 ZIP은 수정하지 않았다.
- ZIP의 Python 스크립트와 Blender 파일은 실행하지 않았다. CI, Pi 접속, 브라우저 벤치마크, 로컬 LLM 측정을 수행하지 않았다. A7은 로컬 정적 조사만 수행한다.
- `.blend` 3개가 존재하며 모두 `BLENDER-v403` 헤더를 확인했다: `source_five.blend` (19,287,336 bytes), `pocket_companions_rigged.blend` (13,379,316 bytes), `kurimanju_source/kurimanju_source.blend` (1,644,380 bytes). 내부 편집 가능성/정상 로드는 아직 확인하지 않았다.
- 모델, ZIP, 참고 이미지, vendor 코드는 이 커밋에 포함하지 않는다. 임시 추출 경로는 보존형 자산 저장소가 아니다.

## 2. 독립 GLB 구조 검사 결과

신규 `software/scripts/three_d/inspect_glb.py`는 Python 표준 라이브러리만 사용한다. GLB v2 헤더/길이, 청크 경계, embedded BIN 크기, bufferView 범위를 확인하고 JSON 구조를 목록화한다. 모델 코드를 실행하거나 네트워크에 접근하지 않는다. 이 도구는 전체 glTF 적합성 검사기가 아니며 accessor 바이너리 값, 인덱스 유효성, inverse-bind 행렬, 실제 관절 가중치/변형, 모프의 시각적 효과를 검증하지 않는다.

| 자산 | GLB bytes | 인덱스 기준 삼각형 수 | primitive 수 | material 수 |
|---|---:|---:|---:|---:|
| chiikawa | 445,016 | 8,100 | 4 | 4 |
| usagi | 474,784 | 8,812 | 4 | 4 |
| speaki | 1,046,308 | 22,172 | 11 | 11 |
| hachiware | 565,908 | 10,374 | 5 | 5 |
| kurimanju | 476,880 | 8,736 | 5 | 5 |

공통으로 각 GLB에 mesh 1개, skin 1개/관절 9개가 존재한다. 모든 primitive에 `JOINTS_0`, `WEIGHTS_0` 및 morph target 3개가 있다. mesh target 이름은 `Blink`, `Talk`, `Smile`이다. `Idle`, `Wave`, `Hop`, `Listen`, `Talk`, `Sleep` 6개 클립 각각에 translation/rotation/scale/weights 채널이 있으며 input accessor의 최대 시간은 약 3.041667초다. 이는 메타데이터상의 시간이며 재생 실측 길이가 아니다. 외부 buffer/image URI와 required extension은 5개 모두 없다. primitive 수는 실제 렌더링 draw-call 측정값이 아니다.

| 자산 | SHA-256 |
|---|---|
| chiikawa.glb | `c152b9315aafc682dbfab7d3e8cc442fb2ce64ff4d34d81474536dd3a472bd71` |
| usagi.glb | `79ac8c9a8a1f45527611234c3f306cd9748b2b10f12b36c41feb2e8b5410a7b3` |
| speaki.glb | `4b8af702f3b4f6f9e655afb1c17319944d2be127cd6800d4c3eb3504304e20d1` |
| hachiware.glb | `e135331f5a81dcb7e154d7df59ba03fa2df314dd8d2a47b0f9e5e7a7556013d6` |
| kurimanju.glb | `6db8505b397471981425cd1d1dbde5239c49f671dd47771f1d97b538d6c23692` |

재현 명령(저장소 루트, 검토·추출된 디렉터리를 명시):

```sh
python3 software/scripts/three_d/inspect_glb.py /private/tmp/a4-volume-v3-inspection/*.glb > /private/tmp/a4-volume-v3-inspection-report.json
```

## 3. 출처·권리 수용 조건

패키지 README는 개인 프로젝트용 스타일화 모델이며 공식 모델이 아니고 원 캐릭터 권리는 원 권리자에게 있다고 설명한다. 쿠리만쥬 하위 README/reference_notes에는 `https://chiikawamarket.jp/collections/kurimanju` 및 공식 샵 이미지 URL이 출처로 기록되어 있다. 이는 패키지 내 출처 메모를 읽은 결과이며 A7이 웹 원본 또는 이용 허락을 검증한 것이 아니다. 나머지 4캐릭터의 개별 제작/참조 이력과 사용 권한은 이 자료만으로 확정할 수 없다.

28개 파일 목록에는 독립 LICENSE 파일이 없다. `three.module.js` 헤더에는 Three.js Authors / MIT / revision 170 표시가 있으나 vendor 배포에 필요한 라이선스 전문, 버전 고정 및 파일 무결성 확인은 별도 수용 항목이다. 라이브러리 표시가 캐릭터 모델의 사용 권리를 부여하지 않는다.

수용 전 각 캐릭터별 제작자·제공자, 참조 출처, 수정 이력, 허용 용도(개인 로컬 실행/사적 저장/재배포/공개 배포)를 기록한다. 불명확한 권한은 불명확하다고 유지하고 공개 저장소·릴리스 자산에 넣지 않는다. 원본 ZIP과 출처 메모/해시는 함께 보관하고 최적화본은 별도 이름/해시로 관리한다. 원본을 덮어쓰지 않는다. 자산 수용은 코드 통합 승인과 분리한다.

## 4. 기존 코드와 분리할 경계

- `pocket_pi/state.py`: 5개 캐릭터 ID와 `Companion`, `Mood` 상태를 소유한다. 이 ID를 3D manifest 키로 재사용한다.
- `pocket_pi/app.py`: `App.event/tick`이 입력, 대화 세대 번호와 취소, 감정 우선순위 및 잠자기를 처리한다. `frame`은 현재 Pillow 렌더러 결과를 반환한다. `available_motions`는 2D `animation.json`을 읽으므로 3D capability와 직접 혼용할 수 없다.
- `pocket_pi/render.py`: PNG/GIF/APNG 기반 `Renderer.draw/sprite`와 이미지 캐시를 담당한다. GLB 로딩을 이 클래스에 섞지 않는다.
- `pocket_pi/display.py`, `hdmi_ui.py`: Tk/Pillow 기반 표시와 입력이다. WebGL이 현재 Tk canvas에 이미 통합되어 있다고 가정하지 않는다.
- `app.py --mode`는 desktop/demo/pi/hdmi만 지원한다. `pyproject.toml`에는 3D 런타임 의존성이 없다.
- 기존 `scripts/render_hachiware_blender.py`는 하치와레 고정 이름/카메라/클립으로 PNG를 만드는 오프라인 Blender 스크립트다. 이번 5캐릭터 GLB 런타임이나 호환 검증기로 간주하지 않는다.

제안 구조(아직 구현하지 않음):

```text
App / Companion / voice cancellation (기존 상태 소유권 유지)
    -> versioned visual snapshot + capability adapter
        -> 2D: 기존 Renderer -> TkDisplay (기본 경로)
        -> 3D: 별도 localhost viewer -> WebGL canvas (명시적 선택)
```

1. 첫 단계는 ZIP의 독립 뷰어로 재생 QA만 수행한다. 앱 상태·음성·GPIO 연결은 없다.
2. 통합 단계에서는 별도 `three_d` 모듈/선택 인자 및 외부 자산 manifest를 추가한다. 기본 2D와 기존 사용자 설정 파일은 유지한다. 예: 제안 인자 `--visual-backend three-d --three-d-assets /private/path`는 현재 구현된 명령이 아니다.
3. visual snapshot은 `schema_version`, `sequence`, `character`, `mood`, `emotion`, `intensity`, `sleeping`, `animation_elapsed_ms` 정도로 제한한다. 음성 원본/대화 이력/로컬 LLM URL은 브라우저로 보내지 않는다. 자막은 필요 시 현재 표시 문구만 `textContent`로 처리한다.
4. 상태 변경은 기존 `App.event` 큐로만 들어오게 한다. 허용 입력은 next/touch/cancel 등 명시 목록으로 제한하고 클라이언트가 임의 경로·설정·명령을 지정하지 못하게 한다. 순번이 오래된 상태/캐릭터 로드 결과는 폐기한다.
5. 통신이 필요하면 loopback에만 바인딩하고 Origin 검사/세션 토큰/크기 제한을 둔다. 자산은 manifest의 허용 파일만 서비스한다. 홈/ZIP 전체/설정 디렉터리 공개 또는 OS 보안설정 변경은 필요 없다.
6. 3D 로딩/렌더러 실패 시 원인을 표시하고 명시적 2D 복귀를 제공한다. 캐릭터를 대체 모델로 바꾸지 않는다. GLB나 클립이 없으면 capability를 비활성화한다.
7. 캐릭터 교체 때 mixer/action/geometry/material/texture를 해제한다. 동시 상주 1캐릭터로 시작하고 비활성 탭의 프레임 처리를 멈춘다. context-loss/복구 및 앱 종료도 검증한다.

## 5. 상태와 클립 매핑 초안

실제 행동 의미와 사용자 선택을 확인한 뒤 manifest에 확정한다. 클립 이름만으로 감정/동작 정확성을 보장하지 않는다.

| 기존 상태/선택 | 후보 클립 | 처리 조건 |
|---|---|---|
| idle / neutral | Idle | 반복 |
| listen | Listen | 대화 입력 동안 반복 |
| speak | Talk | 실제 재생 상태에만 연결; 음소 립싱크라고 표시하지 않음 |
| think, error, tilt, dark | Idle | 미지원 상태는 자막/기존 UI로 구분, 새 표정 발명 금지 |
| 명시적 wave / hop 선택 | Wave / Hop | 단발 재생 후 Idle, 대화 상태보다 낮은 우선순위 |
| sleeping | Sleep | 잠자기 상태가 해제되면 즉시 중단 |
| cleaning | 미지원 | 2D cleaning 기능을 3D에서도 된다고 표시하지 않음 |

모든 클립에 weights 채널이 있으므로 별도 blink/talk morph 제어를 동시에 적용하면 값이 충돌할 수 있다. 초기에는 클립이 얼굴을 소유하게 하고, 모프 혼합은 채널 마스킹 및 중립 복귀를 검증한 후 추가한다. 사용자 취소/캐릭터 교체 시 기존 음성 세대 무효화 로직을 보존하고 3D action도 함께 초기화한다.

## 6. ZIP의 독립 viewer 실행 경로와 보완점

ZIP에는 `viewer/index.html`과 로컬 `three.module.js`, `GLTFLoader.js`, `BufferGeometryUtils.js`가 있다. import map은 로컬 vendor를 가리키고 모델은 `../<character>.glb`로 로드한다. GLB는 외부 이미지/버퍼가 없다. 따라서 코드 구조상 오프라인 실행 가능한 구성이나, 실제 브라우저 재생 및 외부 요청 0건 여부는 미확인이다. 파일 내용을 검토한 뒤 실행하며 ZIP 스크립트를 자동 실행하지 않는다.

README의 “이 폴더”라는 설명은 모호하므로 **GLB와 viewer를 함께 포함하는 추출 루트**에서 서버를 시작해야 한다. A0/검증 담당자가 다음처럼 실행한다(아직 A7은 실행하지 않음):

```sh
python3 -m http.server 8000 --bind 127.0.0.1 --directory /private/tmp/a4-volume-v3-inspection
# 같은 기기의 브라우저: http://127.0.0.1:8000/viewer/
```

운영 배포에는 검토된 GLB 5개와 viewer/vendor, 출처/라이선스만 별도 private staging에 복사하고 그 디렉터리만 서비스한다. Python/Blender 원본과 개인 파일을 웹 루트에 넣지 않는다. Pi에서는 A0가 허용된 로컬 데스크톱 세션에서만 실행한다.

현재 viewer는 1캐릭터, DPR 1, 그림자 없음, antialias 없음으로 시작하며 30초 평균 FPS/p95 프레임 간격 다운로드 기능을 포함한다. 이는 앱과 연결된 성능 측정기가 아니다. 다음을 보완한 후 성능 증거로 사용한다:

- 캐릭터/클립/창 크기 변경, 탭 비활성화, 로딩 실패 시 측정 취소 또는 표본 무효화. 시작 프레임 간격 제외 및 warm-up 후 수집.
- 샘플에 asset hash, 코드 revision, 브라우저/GPU/OS, 해상도/DPR, 클립, 숨김 여부, warm-up/측정 길이를 기록. p50/p95/p99, 프레임 수, 실제 elapsed를 함께 저장.
- 빠른 캐릭터 변경에서 오래된 load 결과의 자원을 해제한다. 현재 token 비교는 오래된 결과를 무시하지만 해제하지 않는다. 종료 시 geometry/material뿐 아니라 texture/mixer 리소스도 정리한다.
- `active.play()` 전에 클립 부재를 처리하고 로드 실패 후 이전 모델을 새 선택 모델로 오인하게 표시하지 않는다.
- 드래그 회전을 model root에 직접 적용하면 애니메이션 트랙과 충돌하는지 확인한다. 별도 pivot 사용을 검토하고 발/루트 이동 및 카메라 프레이밍을 5종 모두 QA한다.
- vendor 라이선스/버전 고정, JS parse 확인, 실제 브라우저 네트워크 패널/오프라인 재시작 확인을 완료한다. 코드에 있는 문서 예시 URL을 실행 중 네트워크 호출과 혼동하지 않는다.

## 7. 수용 체크와 단계별 완료 기준

| 단계 | 검사 | 현재 상태 / 다음 담당 |
|---|---|---|
| 입력 | ZIP 해시·경로·크기, 원본 보존 | A7 완료 |
| 구조 | GLB 헤더/BIN/bufferView 및 9관절·3모프·6클립 목록 | A7 완료; full conformance 아님 |
| 바이너리 | accessor 범위/stride, indices, 유한값, weights 합, inverse bind, 애니메이션 input 단조성 및 output 개수 | 미검증; 별도 적합성 검사 필요 |
| 자산 권리 | 캐릭터별 출처/허용 용도, vendor license 전문 | 미확정; 배포 전에 해결 |
| 시각 | 5종 × 6클립, 정면/측면/후면, loop seam/관통/클리핑/발 접지, 모프 0→1 | 미검증; 실제 재생 및 캡처 필요 |
| Blender | 자동실행 비활성화 상태에서 원본 열기 및 GLB roundtrip | 미검증; 포함 보고서 재실행하지 않음 |
| 브라우저 | 오프라인 로드, 빠른 50회 캐릭터 교체, 실패/복구, 메모리 안정화 | 미검증; 독립 viewer 보완 후 |
| 앱 통합 | 상태 매핑, 취소·메모리 삭제·캐릭터 교체·잠자기·설정·2D 복귀 | 미구현; 별도 변경/검증 |
| Pi / LLM | 아래 측정표 | A0 전용; A7 미수행 |

자산 로드 한도는 초기 정책값으로 파일당 8 MiB, 1캐릭터 상주, 외부 URI 불허를 제안한다. 현재 5개 GLB는 크기 조건을 충족한다. GPU 메모리/decoded geometry 제한은 실제 측정 후 정한다. 삼각형/파일 크기만으로 목표 FPS 충족이라고 판정하지 않는다.

## 8. A0 전용 Pi 및 로컬 LLM 검증 인계

사용자가 Pi 성능측정과 로컬 LLM 측정을 허용했다는 배정을 받았으나 A7의 Pi 접근 권한으로 확대하지 않는다. 최신 자산이 없으면 최신 3D FPS를 측정할 수 없고, 이번에는 자산에 접근했으므로 A0가 동일 ZIP/GLB 해시를 확인한 뒤 측정할 수 있다. 로컬 LLM 단독 측정은 3D 자산 유무와 독립적이다.

- 장치/OS/브라우저/GPU 드라이버, 실제 HDMI 해상도, 전원·냉각·온도·throttle 상태, 소프트웨어/GLB 해시를 기록한다.
- 동일 해상도에서 2D 기준, 3D 단독(5종 각각 Idle/Talk/Hop), LLM 단독, 3D+LLM 동시를 분리한다. 30초 warm-up, 60초 수집 × 3회는 제안 프로토콜이며 아직 실행 결과가 아니다.
- 3D: frame interval p50/p95/p99/평균 FPS, 긴 프레임 수, process RSS 및 가능하면 GPU 메모리, CPU/온도/throttling, 캐릭터 전환 시간. 우선 제안 목표 30 FPS 및 p95 ≤ 33.3 ms를 A0가 제품 요구와 확인한다. 이는 성능 보증/달성 결과가 아니다.
- LLM: 모델 식별자·파일 해시·양자화·context·thread 설정, 고정 프롬프트/출력 길이, cold/warm load, TTFT, decode tok/s, RSS를 기록한다. ASR/TTS 시간은 별도 열로 분리한다. 개인 대화/녹음은 벤치마크 자료에 저장하지 않는다.
- 동시 실행 결과는 각 단독 대비 프레임/TTFT/메모리 차이를 보고한다. 실패 시 DPI/해상도/그림자/후처리/동시 상주 수를 명시적으로 조정하고 동일 조건 재측정한다. 자동 모델 다운그레이드나 사용자 설정 덮어쓰기를 하지 않는다.
- 결과를 받기 전에는 “Pi 3D 지원 검증 완료”, “실시간 립싱크”, “5종 전체 안정 FPS”라는 완료 문구를 사용하지 않는다.

## 9. 이 변경의 로컬 검증과 제한

5개 GLB를 신규 검사기로 읽어 위 표와 hash/skin/morph/clip 정보를 재현했다. truncated header, 잘못된 GLB magic, 잘못된 chunk 길이는 비정상 종료로 거부하는지 확인했다. Python 구문 컴파일과 `git diff --check`도 통과했다. CI나 기존 앱/사용자 설정을 실행하지 않는다. 기존 제품 코드는 바꾸지 않았으므로 이번 검사 성공을 제품 통합 테스트 성공으로 해석하지 않는다.

## 10. 후속 독립 벤치마크 구현 (2026-11-15, A7)

`software/scripts/three_d/serve_benchmark.py`, `benchmark.html`, `benchmark.js`를 추가했다. 이는 위 6절 ZIP 원본 viewer와 별개인 로컬 검증 도구이며 앱 통합 단계는 여전히 미구현이다. 실행/설정/CDP 결과 계약은 [도구 README](../scripts/three_d/README.md)에 기록했다. 5종 Idle 각 3초 warm-up+15초 수집, 6클립 선택, 3모프 수동 QA와 표본 무효화/리소스 해제를 구현했다. 이 설정은 빠른 독립 viewer 측정용이며 위 8절의 장시간/LLM 동시 검증을 대체하지 않는다. 로컬 HTTP 경계 테스트와 구문 검사를 수행했고, 실제 브라우저 실행과 Pi 실측은 A0가 수행해야 한다. 새 도구는 ZIP 자산/vendor를 Git에 복사하지 않으며 명시한 staging 파일만 loopback으로 제공한다.
