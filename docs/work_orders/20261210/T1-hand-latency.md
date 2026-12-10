# T1. 손 추적 지연 계측 → 최적화

현재 코드 분석 결과 (`software/pocket_pi/web/static/hand/`):

| 위치 | 현재 | 지연 영향 |
|---|---|---|
| `control.mjs` `cameraOptions` | `frameRate: {ideal: 10, max: 10}` | 카메라 자체가 100ms 간격 → 평균 ~50ms + 최악 100ms 대기 |
| `control.mjs` `interval = 100` | 100ms마다 1회만 추론 | 위와 겹쳐 사실상 10Hz 상한 |
| `detector.mjs` `createImageBitmap(video)` | 메인 스레드에서 640×480 원본 복사 후 워커 전송 | 복사·전송 비용, 모델 입력보다 큰 해상도 |
| `worker.js` | `delegate: "CPU"` 고정, 검출 옵션 기본값 | GPU(WebGL) 위임 미시도 |
| `pinch.mjs` / `contact.mjs` | 필터 없음, 판정이 프레임 수 기반(`fistSamples >= 2`) | 떨림을 임계값으로 버티느라 반응이 늦고, fps 바뀌면 판정 시간이 바뀜 |
| 문서 | `REAL_MODEL.md`: "물리 카메라의 지연이나 Pi의 프레임 속도를 측정하는 검사는 아니다" | 실측 지연 데이터가 없음 |

```
저장소 Phjrab/pocket-pi-companion, 브랜치 integrate/desk-mate-web-20261129 에서 feat/hand-latency 브랜치를 만든다.
대상: software/pocket_pi/web/static/hand/{control.mjs,detector.mjs,worker.js,pinch.mjs,contact.mjs}

1단계 — 계측 먼저 (최적화 전 기준값 확보)
- 프레임마다 다음 시각을 기록하는 경량 텔레메트리 추가:
  t_frame(requestVideoFrameCallback의 metadata.captureTime 또는 expectedDisplayTime),
  t_send(워커로 보낸 시각), t_result(워커 결과 수신), t_apply(updateGesture 완료).
- 워커 안에서 detectForVideo 순수 추론 시간도 측정해 결과에 포함.
- URL 쿼리 ?handdebug=1 일 때만 화면 구석에 p50/p95(최근 120프레임)와 실효 추론 Hz를 표시하고,
  window.__handStats 로 JSON을 노출. 기본 상태에서는 오버헤드 0.
- software/scripts/ 에 Playwright로 __handStats를 30초 수집해 JSON으로 저장하는 스크립트 추가
  (기존 software/tests/web_hand_model_browser.cjs 의 합성 비디오 입력 방식 재사용).

2단계 — 최적화 (각 항목을 별도 커밋, 커밋마다 1단계 수치 비교를 커밋 메시지에 기록)
a. 카메라 30fps 요청(ideal 30), 고정 interval 제거. 이전 추론이 끝나면 가장 최신 프레임으로 바로 다음 추론
   (processing 플래그 유지 = 큐 쌓임 방지, 오래된 프레임은 버림).
b. createImageBitmap(video, {resizeWidth: 320, resizeHeight: 240, resizeQuality: "low"}) 로 축소 전송.
   320/256/480 폭을 설정값으로 두고 정확도(합성 입력의 랜드마크 오차)와 지연을 비교.
c. worker.js: delegate "GPU" 시도 → 실패 시 "CPU" 자동 폴백, 실제 사용된 delegate를 __handStats에 기록.
   minHandDetectionConfidence / minHandPresenceConfidence / minTrackingConfidence 를 설정값으로 노출
   (VIDEO 모드에서 추적이 유지되면 손바닥 검출을 생략하므로 추적 신뢰도 값이 지연에 영향).
d. 커서 좌표에 One Euro 필터(minCutoff, beta 설정값) 적용. 필터는 표시 좌표에만,
   제스처 판정은 필터 전/후 중 어느 쪽을 쓸지 명시.
e. 커서 표시를 추론 주기와 분리: requestAnimationFrame에서 마지막 두 결과로 짧게(최대 1프레임) 외삽.
f. pinch.mjs/contact.mjs 의 프레임 수 기반 판정(fistSamples >= 2 등)을 시간 기반(ms)으로 바꾸고,
   GRAB_RATIO/RELEASE_RATIO 히스테리시스는 유지. 쓰다듬기 650ms/200ms 임계는 설정값으로 분리.

제약:
- 기존 web 손동작 테스트(브라우저 6개 포함)와 docs/demo_ready/20261202/hand 의 시연 흐름(잡기·이동·놓기, 쓰다듬기,
  주먹→펴기 놀람, 메뉴 집기)이 그대로 통과해야 한다.
- 모델 파일(hand_landmarker.task)과 vendor 번들은 교체하지 않는다.
- Pi 5 + Chromium + C920(640×480) 이 목표 환경. GPU delegate가 Pi에서 느리면 CPU를 기본으로 남긴다.

완료 조건: docs/demo_ready/ 아래 새 폴더에 전/후 p50·p95 지연과 실효 Hz 표(Mac 합성 입력 기준)를 기록하고,
Pi 실측은 "Pi에서 실행할 명령"으로 문서화(내가 직접 Pi에서 돌릴 예정).
```

작업 지시서 목록: [README](README.md)
