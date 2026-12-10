# Codex 작업 지시서 2차 (2026-12-10)

1차 지시서(T0~T6) 중 T0·T1·T3는 Claude Code가 PR로 올렸다. 이 폴더는 그 결과를 이어받아 Codex가 맡을 작업이다.

## 현재 상태 (2026-12-10 17시 기준)

| 지시서 | PR | 상태 | 확인 결과 |
|---|---|---|---|
| T0 CI 복구 | #3 `fix/ci-green` | 열림, 미병합 | Linux·Python 3.12에서 515개 통과(skip 6). GitHub Actions는 계정 결제/지출 한도 문제로 실행되지 않음 |
| T1 손 추적 지연 | #4 `feat/hand-latency` | 열림, 미병합 | Mac 합성 입력 기준 커서 갱신 간격 p50 118→48ms, 추론 7→22Hz. 설정은 `hand/config.mjs`에 모임. Pi 실측은 안 함 |
| T3 센서 점검 | #5 `chore/sensor-audit` | 열림, 미병합 | `/selftest`, `software/docs/SENSOR_USAGE.md`, DHT11 반응, 조이스틱 X, `text_chat.sensor_block`(기본 꺼짐) 추가. 실기기 확인과 실모델 환각 비교는 대기 |
| T2 손동작 기믹 | 없음 | 미착수 | → **C2** |
| T4 페르소나 프롬프트 v2 | 없음 | 미착수 | → **C1** |
| T5·T6 데이터셋·학습 | 없음 | 이번 범위 아님 | 데이터셋은 사람이 검수하고, 학습은 별도 PC에서 진행 |

#3·#4·#5를 로컬에서 차례로 병합하면 충돌 없이 합쳐진다. 합친 상태에서 Python 529개 통과(skip 6), 손·센서 node 단위 테스트도 통과했다.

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
