# Pocket Pi 개선 작업 지시서 (2026-12-10)

기준 브랜치: `integrate/desk-mate-web-20261129` (tip `df25a348`, 실제 Pi 배포본과 가장 가까운 제품 브랜치).
main(`b2bf133`)에는 웹 UI·손동작·Desk Mate 하드웨어 코드가 없으므로 main 기준으로 작업하지 않는다.

각 프롬프트는 독립적으로 Codex에 붙여 넣을 수 있게 작성했다. 순서는 **T0 → (T1, T2, T3 병렬 가능) → T4 → T5 → T6**을 권장한다.

각 파일의 코드 블록이 Codex에 넘길 지시문이다. 블록 위의 표와 요약은 근거 자료다.

| ID | 작업 |
|---|---|
| T0 | [CI 복구 (모든 작업의 전제)](T0-ci-green.md) |
| T1 | [손 추적 지연 계측 → 최적화](T1-hand-latency.md) |
| T2 | [손동작 상호작용 기믹 추가](T2-hand-gimmicks.md) |
| T3 | [센서 입출력 점검 및 정리](T3-sensor-audit.md) |
| T4 | [대화 품질: 파인튜닝 전에 할 것 (저비용)](T4-persona-prompt-v2.md) |
| T5 | [캐릭터 데이터셋 구축 도구](T5-persona-dataset.md) |
| T6 | [RTX 3060 LoRA 학습 및 Pi 배포](T6-persona-lora.md) |

## 2차: Codex 지시서

T0·T1·T3 PR(#3·#4·#5) 결과를 반영한 Codex용 지시서는 [codex/README.md](codex/README.md)에 있다. T2·T4는 여기서 C2·C1로 대체된다.

## 학습 데이터 전달

T5에서 만든 데이터셋·학습 스크립트 묶음(`persona-train-bundle-YYYYMMDD.zip`)은 Google Drive로 학습 PC(RTX 3060)에 전달한다.
학습 PC에서 `README_TRAIN.md` 절차로 학습한 뒤 결과 묶음(`persona-lora-result-YYYYMMDD.zip`)을 다시 Drive에 올리고, T6의 Pi 배포 절차를 따른다.
데이터셋 JSONL과 zip은 저장소에 커밋하지 않는다.

## 범위에서 제외

- 스피커(8Ω 1W 유닛, I2S 앰프 포함)는 사용하지 않는다. 오디오 출력은 HDMI, 효과음은 기존 부저 3개를 사용한다.
- 실제 Pi 배선과 실행 중인 서비스는 Codex 작업에서 변경하지 않는다. Pi 실측은 각 지시서가 문서화한 명령으로 사람이 실행한다.
