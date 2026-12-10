# Codex 작업 지시서 2차 (2026-12-10)

1차 지시서(T0~T6) 중 T0·T1·T3는 Claude Code가 PR로 올렸다. 이 폴더는 그 결과를 이어받아 Codex가 맡을 작업이다.

## 현재 상태 (2026-12-10)

| 지시서 | PR | 통합 브랜치 병합 커밋 | 검증 결과와 남은 일 |
|---|---|---|---|
| 2차 작업 지시서 | [#2](https://github.com/Phjrab/pocket-pi-companion/pull/2) | [d60a62d7](https://github.com/Phjrab/pocket-pi-companion/commit/d60a62d7d617f2b9be3a4ce888b35740288335cc) | Linux 소급 확인은 Python 515개 실행, 실패 12, 오류 0, 건너뜀 2. Node 23개 통과. 최초 Windows 검사는 508개 실행, 실패 18, 오류 49, 건너뜀 7. 기준 실패를 기록하고 CI 복구 PR로 진행. |
| T0 CI 복구 | [#3](https://github.com/Phjrab/pocket-pi-companion/pull/3) | [98cc5f1f](https://github.com/Phjrab/pocket-pi-companion/commit/98cc5f1f0c72d5496087820736d63144632a4ef4) | Python 515개 실행, 7개 건너뜀, 실패·오류 0. Node 23개 통과.  |
| T1 손 추적 지연 | [#4](https://github.com/Phjrab/pocket-pi-companion/pull/4) | [87e52f5b](https://github.com/Phjrab/pocket-pi-companion/commit/87e52f5bfce7c8b6c357d06c8b32c1a54f634aed) | Python 515개 실행, 7개 건너뜀, 실패·오류 0. Node 30개 통과. Pi 카메라 지연 실측 대기. |
| T3 센서 점검 | [#5](https://github.com/Phjrab/pocket-pi-companion/pull/5) | [b6d473b6](https://github.com/Phjrab/pocket-pi-companion/commit/b6d473b65e9c547bb04a2425454790813f33ab33) | Python 529개 실행, 2개 건너뜀, 실패·오류 0. Node 35개 통과. 최초 검증은 7개 건너뜀. 원본 ZIP과 Xvfb를 추가해 재검증. /selftest 실기 대기. |
| C3 브라우저 테스트 | [#7](https://github.com/Phjrab/pocket-pi-companion/pull/7) | [49c54f47](https://github.com/Phjrab/pocket-pi-companion/commit/49c54f470a777dcf58b4b4c70019027d8fdffcc7) | Python 529개 실행, 2개 건너뜀, 실패·오류 0. Node 49개 통과. Ubuntu Chromium에서 UI·환경·실제 손 모델·제스처·배치 5종 통과. |
| C1 페르소나 프롬프트 v2 | [#6](https://github.com/Phjrab/pocket-pi-companion/pull/6) | [87847fcc](https://github.com/Phjrab/pocket-pi-companion/commit/87847fcc9ae72dd67b4e31791c8d1f5f041da391) | Python 540개 실행, 2개 건너뜀, 실패·오류 0. Node 49개 통과. CPU 실모델 408턴 완료. 간접 관측 오답이 남아 sensor_block 기본값은 꺼짐. |
| C2 손동작과 가위바위보 | [#8](https://github.com/Phjrab/pocket-pi-companion/pull/8) | [2db38653](https://github.com/Phjrab/pocket-pi-companion/commit/2db38653b83000753a54315222c8f6a88881684b) | Python 543개 실행, 2개 건너뜀, 실패·오류 0. Node 57개 통과. 합성 및 브라우저 회귀 검증 완료. C920 인식률·OLED·부저·LED 실물 확인 대기. |
| T5·T6 데이터셋·학습 | — | — | 별도 작업. 데이터셋 사람 검수와 별도 PC 학습 대기. |

검증 환경은 Ubuntu 24.04와 Python 3.12다. 실제 장치 측정은 아래 문서의 명령과 각 PR의 사람 확인 체크리스트를 따른다.

- [테스트 실행](../../../../software/tests/README.md) · [센서 배포 프로필과 점검](../../../../software/docs/SENSOR_USAGE.md)
- [페르소나 실모델 비교와 Pi 재현](../../../../software/docs/verification/persona-quality-20261125/C1-PERSONA-PROMPT-V2.md) · [손동작 및 실물 확인](../../../../software/docs/INTERACTIONS.md)

복구할 때는 해당 병합 커밋의 첫 번째 부모를 기준으로 되돌리기 PR을 만들고 같은 회귀 검사를 실행한다. PR #1은 main 대상의 열린 PR이다.

## 시작 조건 — 기존 PR 병합 (Codex가 직접 한다)

작업 전에 Codex가 아래 순서로 `integrate/desk-mate-web-20261129`에 병합한다. 각 단계는 앞 단계가 끝난 뒤에 진행한다.

1. #2 `docs/work-orders-20261210` (지시서 문서만 있음)
2. #3 `fix/ci-green`
3. #4 `feat/hand-latency`
4. #5 `chore/sensor-audit`

병합 규칙:
- squash나 rebase를 쓰지 않고 merge commit(`--no-ff`)으로 병합한다. #4 커밋 메시지에 단계별 측정값이 있어서 보존해야 한다.
- 각 병합 직후 `python -m unittest discover -s software/tests`(web extra 설치)와 `node --test`로 손·센서 단위 테스트를 돌린다.
  통과해야 다음 병합으로 넘어간다. #3이 들어간 뒤로는 Python 실패 0이 기준이다.
- 충돌이 나거나 테스트가 실패하면 그 PR은 병합하지 않는다. 원인을 PR 댓글이나 보고에 적고 멈춘다. 충돌을 임의로 해결해서 밀어 넣지 않는다.
- 병합 방법: `gh pr merge <번호> --merge`를 쓸 수 있으면 그것을 쓴다. 안 되면 로컬에서 `git merge --no-ff`를 한 뒤 integrate 브랜치를 push한다. 이 경우 GitHub이 PR을 병합됨으로 표시하는지 확인한다.
- integrate 브랜치에 force push하지 않는다. PR #1(integrate → main)은 건드리지 않는다.

## 새 작업(C1~C3) PR의 병합

- C1~C3 PR도 같은 규칙으로 Codex가 병합한다. 조건: 로컬 테스트 통과, PR 설명 작성 완료, 완료 조건 충족.
- 사람 확인이 필요한 항목(Pi 실측, 실물 체크리스트)이 남아 있어도 병합할 수 있다. 그 항목은 PR 설명의 "남은 일"과 아래 상태표에 남긴다.
- C2는 다른 PR과 같은 파일(메뉴 UI, devices.py)을 건드릴 수 있다. 먼저 병합된 PR 위로 브랜치를 갱신(merge)한 뒤 테스트를 다시 돌리고 병합한다.
- 모든 병합이 끝나면 이 README의 상태표를 갱신하는 커밋을 integrate 브랜치에 추가한다.

## 순서

| ID | 작업 | 선행 |
|---|---|---|
| C1 | [페르소나 프롬프트 v2](C1-persona-prompt-v2.md) | 기존 PR 병합 |
| C2 | [손동작 기믹](C2-hand-gimmicks.md) | 기존 PR 병합 |
| C3 | [브라우저 테스트 정비](C3-browser-tests.md) | 기존 PR 병합 |
| C4 | [REV E 레거시 분리 (선택)](C4-legacy-rev-e.md) | C1~C3 병합 후 |

C1, C2, C3은 대부분 서로 다른 파일을 다루므로 병렬로 진행할 수 있다. 병합은 C3 → C1 → C2 순서를 권장한다(테스트 정비가 먼저 들어가야 뒤 PR의 검증이 정확해진다).

## 모든 지시서에 공통인 규칙

- 브랜치는 `integrate/desk-mate-web-20261129`에서 만들고, PR의 base도 그 브랜치로 한다. 지시서 하나에 PR 하나.
- Codex는 Raspberry Pi에 접속할 수 없다. Pi에서만 확인할 수 있는 것은 **"Pi에서 실행할 명령"과 "사람 확인 체크리스트"로 문서화**하고 PR 설명의 "남은 일"에 적는다. 확인했다고 쓰지 않는다.
- 하드웨어 전제: 실제 장치는 Desk Mate 브레드보드 구성이다(`software/pocket_pi/web/hardware/profile.py`, 배선은 `software/docs/SENSOR_USAGE.md`의 "배포 프로필"). **스피커와 I2S 앰프는 쓰지 않는다.** 효과음은 부저 3개로 내고, 오디오 출력과 I2S 설정은 바꾸지 않는다.
- 테스트를 skip하거나 삭제해서 통과시키지 않는다. 의도된 사양 변경으로 테스트를 고치면 PR 설명에 테스트 이름과 이유를 표로 적는다.
- `python -m unittest discover -s software/tests`(web extra 설치)와 관련 node 테스트가 통과해야 한다. GitHub Actions는 결제 문제로 실행되지 않을 수 있으니, 로컬 실행 결과(실행/실패/오류/skip 수)를 PR 설명에 적는다.
- PR 설명은 한국어로 쓰고 "완료 조건별 결과 / 지시서와 다른 점 / 남은 일 / 사람 확인 체크리스트" 구성을 따른다(#3~#5와 같은 형식).
- 비밀번호, API 키, Pi 접속 정보는 어떤 파일에도 쓰지 않는다.
