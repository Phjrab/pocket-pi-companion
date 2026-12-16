# 손 추적 지연 측정과 최적화 (T1, 2026-12-10)

작업 지시서: [T1](../../../work_orders/20261210/T1-hand-latency.md) (브랜치 `docs/work-orders-20261210`)

## 측정 방법

- `?handdebug=1`을 붙이면 홈 화면 오른쪽 아래에 최근 120프레임의 p50/p95와 실효 Hz가 보입니다. `window.__handStats`로 JSON도 읽을 수 있습니다. 붙이지 않으면 `stats.mjs`를 불러오지 않습니다.
- 처리된 프레임마다 시각 4개를 기록합니다. 모두 `performance.now()` ms입니다.

| 지점 | 의미 |
|---|---|
| `t_frame` | `requestVideoFrameCallback`의 `captureTime`. 없으면 `receiveTime`, 그것도 없으면 콜백 시각. 합성 캔버스 스트림에는 `captureTime`이 없어 콜백 시각을 씀 |
| `t_send` | 축소 복사를 마치고 워커로 보낸 시각 |
| `t_result` | 워커 결과를 받은 시각 |
| `t_apply` | `updateGesture` 완료 시각 |

- 함께 기록하는 값:
  - 워커 안의 순수 `detectForVideo` 시간(`infer`)
  - 커서 갱신 간격(`gap`)
  - 커서 다시 그리기 횟수(`drawHz`)
  - 손 검출 비율
- **표의 `total`은 `t_apply - t_frame`입니다.** 움직이는 손이 실제로 커서에 반영되기까지는 여기에 다음 처리 프레임을 기다리는 시간이 더해집니다. 평균은 `gap/2`, 최악은 `gap`입니다. 그래서 아래 표에 추정치도 함께 적었습니다.
- Mac 입력:
  - 640×480 캔버스 스트림이 앱이 요청한 fps 그대로(기준 10fps, 변경 후 30fps) 손 사진을 좌우로 천천히 움직입니다.
  - 워커, MediaPipe WASM, 모델(`hand_landmarker.task`)은 앱 그대로 실행합니다.
  - 사진: Wikimedia Commons CC0 "Man in hood stretching hand (Unsplash)"의 손 부분을 400×438로 자른 것.
- 측정 환경: Mac Chrome 158.0.8127.108 (Playwright 1.62.1, 시스템 Chrome). 30초 측정에 앞서 3초 워밍업을 버립니다. 수치는 측정 끝 시점의 최근 120프레임입니다.
- 수집 명령:
  ```sh
  node software/scripts/collect_hand_latency.cjs http://127.0.0.1:8899 out.json --photo open-palm.jpg [--query "handcfg=frameWidth:0"]
  node software/scripts/check_hand_accuracy.cjs http://127.0.0.1:8899 accuracy.json open-palm.jpg ok-crop.jpg
  ```

## 전/후 (Mac, 합성 입력)

| | total p50 / p95 | 갱신 간격 gap p50 / p95 | 추론 Hz | 커서 그리기 | 순수 추론 p50 | 손→커서 추정 평균 / 최악 |
|---|---|---|---|---|---|---|
| 전 (`481ef87`, 텔레메트리만) | 34.6–34.9 / 38.2–38.4 ms | 102–118 / 216 ms | 7.2–7.3 Hz | 7 Hz (결과마다) | 21.0 ms | ≈ 90 / 254 ms |
| 후 (`6b594b1`, 3회) | 34.7–36.3 / 48.7–84.0 ms | 47.5–49.2 / 50.6–52.8 ms | 21.7–21.9 Hz | 45.5–46.2 Hz | 20.7–20.9 ms | ≈ 60 / 101–137 ms |

- 전: 카메라 10fps에 100ms 간격 제한까지 겹쳐 실효 7Hz였습니다(앨리어싱 때문에 10Hz보다 낮음).
- 후:
  - 추론이 끝나면 곧바로 가장 최신 프레임을 처리합니다.
  - 추론 중에 도착한 프레임이 기다리는 시간이 `total`에 포함되므로 total p95는 늘었습니다.
  - 대신 갱신 간격이 절반 이하로 줄어 손→커서 지연 추정치는 평균 약 30ms, 최악 약 120ms 줄었습니다.

### 단계별 (각 커밋 메시지에도 기록)

| 커밋 | 변경 | total p50 / p95 | gap p50 / p95 | Hz | 비고 |
|---|---|---|---|---|---|
| `a84dfd4` a | 30fps 요청, 고정 interval 제거, 최신 프레임만 대기 | 35.0 / 82.6 | 48.9 / 50.6 | 21.9 | |
| `47a465b` b | 워커로 320px 축소 전송 | 34.7 / 83.6 | 48.9 / 51.4 | 21.8 | Mac은 복사 비용이 병목이 아님 (아래 표) |
| `8b71f31` c | GPU 시도 후 CPU 폴백, 신뢰도 설정값 | CPU 35.4 / 82.7 | 48.1 / 50.7 | 22.0 | GPU: 추론 16–17ms, gap p95 63–71ms. 기본은 CPU |
| `f750ee0` d | 커서 One Euro 필터 | 49.7 / 83.8 | 48.2 / 51.5 | 22.1 | 정지 손 떨림 1/3, 빠른 이동 지연 약 16ms (단위 테스트 기준) |
| `df5e7a3` e | rAF 커서 외삽 (최대 1 결과 간격, 50ms) | 36.4 / 84.1 | 47.8 / 51.3 | 21.8 | 커서 그리기 45.4Hz |
| `6b594b1` f | 주먹 판정 프레임 수→시간(100ms), 쓰다듬기 임계 설정값 | (위 "후" 행) | | | 10/30fps에서 같은 판정 |

### b. 축소 폭별 정확도 (24개 위치, 사진 2장, 640×480 px 기준 랜드마크 오차)

| 워커 입력 폭 | 검출 | 평균 오차 | p95 | 최대 | detect p50 / p95 |
|---|---|---|---|---|---|
| 640 (축소 안 함, 기준) | 20/24 | 0 | 0 | 0 | 28.0 / 54.8 ms |
| 480 | 20/24 | 4.4 px | 25.9 px | 123.2 px (추적 이탈 1건) | 28.5 / 55.2 ms |
| **320 (기본값)** | 24/24 | 1.1 px | 2.5 px | 4.5 px | 28.0 / 55.8 ms |
| 256 | 24/24 | 1.6 px | 3.2 px | 5.3 px | 27.8 / 55.1 ms |

두 번째 사진은 Wikimedia Commons CC0 `OK_Hand_Gesture.jpg`의 손 부분입니다. Mac에서는 폭에 따른 지연 차이가 잡음 수준이라, 축소 효과는 Pi에서 확인해야 합니다.

### 설정값 (`software/pocket_pi/web/static/hand/config.mjs`)

| 키 | 기본값 | 설명 |
|---|---|---|
| `frameWidth` | 320 | 워커로 보내는 폭. 0이면 원본 |
| `delegate` | `"CPU"` | `"GPU"`면 먼저 시도하고, 시작에 실패하면 CPU로 폴백. 실제 사용값은 `__handStats.delegate`, 실패 이유는 `delegateFallback`에 기록 |
| `minHandDetectionConfidence` / `minHandPresenceConfidence` / `minTrackingConfidence` | 0.5 | MediaPipe 옵션 |
| `cursorMinCutoff` / `cursorBeta` | 1 / 10 | 커서 표시용 One Euro 필터. 단위는 화면 비율/초 |
| `cursorMaxAheadMs` | 50 | rAF 외삽 상한 |
| `fistHoldMs` / `fistGapMs` | 100 / 650 | 주먹을 쥐고 있어야 하는 시간 / 주먹을 잊는 시간 |
| `petHoldMs` / `petStrokeMs` | 650 / 200 | 쓰다듬기 판정 |

- `?handdebug=1&handcfg=delegate:GPU,frameWidth:0`처럼 측정할 때만 바꿀 수 있습니다. `handdebug`가 없으면 기본값만 씁니다.
- **제스처 판정에는 필터 전 좌표를 씁니다.** 잡기, 주먹→펴기, 메뉴, 쓰다듬기, 캐릭터 드래그가 모두 해당합니다. One Euro 필터와 외삽은 그려지는 커서에만 적용됩니다.

## 회귀 확인 (Mac)

- `node --test software/tests/web_hand_*.mjs`: 20개 통과. 새로 추가한 것: `web_hand_stats.mjs`, `web_hand_smoothing.mjs`, 그리고 `web_hand_pinch.mjs`의 10/30fps 테스트.
- `web_hand_gesture_browser.cjs`: 1280×800과 390×700 모두 통과. 잡기·이동·놓기, 쓰다듬기, 주먹→펴기 놀람, 메뉴·타이머, 카메라·검출기 종료를 확인합니다.
- `web_character_placement_browser.cjs`: 통과.
- `web_hand_model_browser.cjs`: 기준 커밋과 이 브랜치 모두 같은 이유로 실패합니다(잡기 대기 시간 초과). 이 테스트의 사진 정렬 상수는 발표 폴더의 `open-palm.png`에 맞춰져 있는데, 대체 사진으로는 손바닥 → OK 손 전환에서 추적이 이어지지 않습니다. 원본 사진으로 다시 실행해야 합니다.
- `web_environment_study_browser.cjs`의 environment 사례: 기준 커밋에서도 같은 오류로 실패합니다("Tree appearance did not reflect the injected LDR state"). 손 추적과는 관계없습니다.
- `web_hand_controls.mjs`의 스케줄 테스트 2개는 의도대로 바꿨습니다. "10Hz 상한"은 "30fps에서 매 프레임, 바쁠 때는 최신 프레임 1개만 대기"로, 추론 완료 후 대기 프레임 처리 검사도 그에 맞췄습니다.

## Pi에서 실행할 명령

Pi(192.168.0.21)에는 node와 Playwright가 없습니다. 그래서 설치 없이 Chromium 오버레이로 읽는 방법을 기본으로 둡니다. 배포된 서비스와 배선은 건드리지 않고, 별도 폴더와 포트(8803)를 씁니다. 카메라를 함께 쓰므로 `pocket-desk-live-ui`가 실행 중이 아닐 때 측정합니다.

1. Mac에서 브랜치를 Pi의 작업 폴더로 복사합니다.
   ```sh
   cd pocket-pi-companion
   git archive 481ef87 software | ssh pi@192.168.0.21 "mkdir -p ~/pocket-pi-work/hand-before && tar -x -C ~/pocket-pi-work/hand-before"
   git archive feat/hand-latency software | ssh pi@192.168.0.21 "mkdir -p ~/pocket-pi-work/hand-after && tar -x -C ~/pocket-pi-work/hand-after"
   ```
   `481ef87`은 텔레메트리만 추가한 "전" 상태입니다.
2. Pi에서 앱을 띄웁니다. 전/후 측정마다 폴더를 바꿔서 실행합니다.
   ```sh
   cd ~/pocket-pi-work/hand-after/software   # 전: ~/pocket-pi-work/hand-before/software
   ~/desk-mate/.venv/bin/python -m pocket_pi.web.application \
     --originals-root ~/pocket-pi-stage-20261125/three-original --devices none --camera-device auto --port 8803
   ```
3. Pi 화면의 Chromium에서 아래 주소를 엽니다.
   - `http://127.0.0.1:8803/?handdebug=1` → 손동작을 켜고 C920 앞에서 손을 30초 이상 천천히 좌우로 움직인 뒤, 오른쪽 아래 값(Hz, total p50/p95, infer p50/p95)을 기록합니다.
   - 같은 방법으로 아래 주소들도 측정합니다(후 폴더에서만):
     - `...?handdebug=1&handcfg=delegate:GPU` (GPU가 실제로 쓰였는지 오버레이 두 번째 칸 확인)
     - `...?handdebug=1&handcfg=frameWidth:0` (축소 없음)
     - `...?handdebug=1&handcfg=frameWidth:256`
   - 개발자 도구 콘솔에서 `copy(JSON.stringify(__handStats))`로 전체 값을 복사할 수 있습니다.
4. Pi에 node와 Playwright를 설치할 수 있다면(설치는 승인 사항), 같은 스크립트로 실제 카메라 값을 30초 수집할 수 있습니다.
   ```sh
   node scripts/collect_hand_latency.cjs http://127.0.0.1:8803 pi-after.json --real-camera --executable /usr/bin/chromium
   ```

결과에 따라 Pi에서 GPU가 CPU보다 빠르고 안정적이면 `delegate` 기본값을 바꾸고, 축소 폭도 다시 고릅니다.

## 남은 일

- [ ] Pi 5 + C920 실측 (전/후, GPU, 축소 폭)
- [ ] 원본 `open-palm.png`로 `web_hand_model_browser.cjs` 재실행
- [ ] Pi 배포 폴더의 `changes.tgz` 덮어쓰기(control.mjs, menu.mjs 등)가 저장소와 같은지 비교. Pi 연결이 끊겨 확인하지 못했습니다
- [ ] 손 움직임 체감 확인 (사람 확인 항목)
