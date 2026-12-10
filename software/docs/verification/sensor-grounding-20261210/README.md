# 대화 센서 블록: 환각 비교 (2026-12-10)

## 상태: 실모델 측정 대기

- Pi의 로컬 모델 서비스는 2026-12-10 확인 시점에 꺼져 있었습니다.
  - 서비스: `pocket-pi-demo-local-886e89a` (llama-server b12375, Qwen3-1.7B-Q4_K_M, :18080)
- 서비스를 시작하려면 사용자 승인이 필요하므로, 실모델 비교는 아직 하지 않았습니다.
- 이 Mac에는 같은 모델 바이너리가 없습니다.
- 오프라인 mock 실행으로는 하니스가 동작하는지만 확인했습니다. mock은 고정 답변이라 비교 수치로는 의미가 없습니다.

## 측정 방법

Pi에서 실행합니다. 배포본은 건드리지 않고, 별도 폴더에 이 브랜치를 풀어서 씁니다.

Mac의 저장소에서 브랜치를 Pi로 보냅니다.

```bash
git archive chore/sensor-audit software | ssh pi@192.168.0.21 'mkdir -p ~/pocket-pi-work/sensor-audit && tar -x -C ~/pocket-pi-work/sensor-audit'
```

Pi에서 측정합니다.

```bash
cd ~/pocket-pi-work/sensor-audit/software
~/desk-mate/.venv/bin/python scripts/evaluate_sensor_grounding.py \
  --endpoint http://127.0.0.1:18080/v1/chat/completions \
  --model-label "Qwen3-1.7B-Q4_K_M; llama.cpp b12375; Pi 5 CPU" > grounding-pi.json
```

- 비교 지표: `summary`의 조건별 `hallucinated_replies`. 관측하지 않은 온도, 습도, 밝기, lx 수치를 말한 답변 수입니다.
- 비교할 조건:
  - `block=off scenario=none` 대 `block=on scenario=none`
  - `block=off scenario=observed` 대 `block=on scenario=observed`
- 질문: persona-quality core 9개, holdout 5개, 간접 방 질문 7개 × 캐릭터 3명. 조건마다 답변 63개입니다.

## 결과

| 조건 | 답변 | 환각 답변 | 오류 |
|---|---|---|---|
| 블록 끔 / 관측 없음 | – | 측정 대기 | – |
| 블록 켬 / 관측 없음 | – | 측정 대기 | – |
| 블록 끔 / 관측 있음 | – | 측정 대기 | – |
| 블록 켬 / 관측 있음 | – | 측정 대기 | – |

참고로, 기존 기록 `docs/verification/stage-20261125/dialogue/BASELINE_REVIEW.md:13`에서는 하치와레와 쿠리만쥬가 센서값 없이 22℃·50%와 22도·60%를 말했습니다. 이 질문은 지금 `device_facts.py`가 결정적인 답변으로 처리합니다. 블록이 겨냥하는 것은 그 경로를 벗어나는 간접 질문입니다.
