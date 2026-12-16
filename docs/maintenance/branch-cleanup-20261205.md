# Pocket Pi 브랜치 정리 기록

원격과 GitHub 설정에서 비공개 저장소를 확인했다. 최초 원격 브랜치 20개 중 제품 tip은 main보다 145커밋, 별도 기록 tip은 7커밋 앞선다. 제품 PR 검증이 실패해 두 통합 및 원래 브랜치 19개의 삭제를 보류했다. 이 보고서만 별도 PR 브랜치에 두었다.

| 브랜치 | 분류 | 조치 | 백업 태그 | 관련 PR | 근거 |
|---|---|---|---|---|---|
| `docs/pi-conversation-v13-20261114` | CONTAINED | 유지 | — | — | `247f9aa5` · v14 기록 후보에 포함 |
| `docs/pi-conversation-v14-20261115` | OPEN | 유지 | — | — | `0dcec418` · 기록 통합 후보. 제품 병합 후 진행 |
| `feat/app-3d-switch-20261115` | CONTAINED | 유지 | — | #1 | `1855edb4` · 제품 후보에 포함 |
| `feat/auto-ascii-all-characters` | CONTAINED | 유지 | — | #1 | `ba4abb95` · 제품 후보에 포함 |
| `feat/character-motions-20261114` | CONTAINED | 유지 | — | #1 | `dc7e4bce` · 제품 후보에 포함 |
| `feat/character-personas-20261114` | CONTAINED | 유지 | — | #1 | `4837aa64` · 제품 후보에 포함 |
| `feat/character-stage-integration-20261125` | CONTAINED | 유지 | — | #1 | `7e0654c5` · 제품 후보에 포함 |
| `feat/chiikawa-original-checkpoint-20261125` | CONTAINED | 유지 | — | #1 | `e09916f4` · 제품 후보에 포함 |
| `feat/chiikawa-volume-checkpoint-20261125` | CONTAINED | 유지 | — | #1 | `3b92da8c` · 제품 후보에 포함 |
| `feat/five-character-integration-20261115` | CONTAINED | 유지 | — | #1 | `cb392c28` · 제품 후보에 포함 |
| `feat/hachiware-2d-20261114` | CONTAINED | 유지 | — | #1 | `eaca7e0b` · 제품 후보에 포함 |
| `feat/hachiware-web-2d-20261114` | CONTAINED | 유지 | — | #1 | `9445a5eb` · 제품 후보에 포함 |
| `feat/hdmi-optional-hardware-20261114` | CONTAINED | 유지 | — | #1 | `c8cdae12` · 제품 후보에 포함 |
| `feat/kurimanju-2d-20261115` | CONTAINED | 유지 | — | #1 | `97794e2a` · 제품 후보에 포함 |
| `feat/pi-device-validation-20261114` | CONTAINED | 유지 | — | #1 | `90d461e8` · 제품 후보에 포함 |
| `feat/three-original-characters-20261125` | CONTAINED | 유지 | — | #1 | `7e0654c5` · 제품 후보에 포함 |
| `feat/three-original-memory-20261126` | CONTAINED | 유지 | — | #1 | `3d04abe7` · 제품 후보에 포함 |
| `integrate/desk-mate-web-20261129` | OPEN | 유지 | — | #1 | `df25a348` · 제품 통합 후보. 공식 CI 실패 |
| `main` | BASE | 유지 | — | — | `b2bf1339` · 점검 당시 기본 브랜치 |
| `sync/pi5-device-20261129` | CONTAINED | 유지 | — | #1 | `aecfe463` · 제품 후보에 포함 |

## 검증 및 통합 조건

- 제품 tip df25a348은 11월 29일 기기 스냅샷 aecfe463 이후 17커밋이다. 12월 2일 기록은 실기 커밋 ce83e70을 식별한다. 12월 4일에는 데스크톱 전체화면 시작과 카메라 동작을 확인했으나 전체 설치본의 SHA 또는 파일 목록은 기록되지 않았다. 현재 Pi 설치본 전체와 제품 tip이 동일한지는 확인되지 않았다. [기기 검증 기록](https://github.com/Phjrab/pocket-pi-companion/blob/df25a3480fe6d65c74134ab0ca34872e9ced1286/docs/demo_ready/20261202/hand/PI_DEPLOY.md)
- 수동 CI의 Python 3.11과 3.13 모두 438개 검사를 실행해 각각 실패 12개, 오류 8개, 건너뜀 5개를 기록했다. CI 환경에 Flask가 없어 8개 웹 테스트 모듈의 import가 실패했다. 별개로 캐릭터·HDMI 메뉴와 테마, 대화 처리 기대값이 현재 구현과 맞지 않는 테스트가 있다. [제품 PR #1](https://github.com/Phjrab/pocket-pi-companion/pull/1) · [공식 CI](https://github.com/Phjrab/pocket-pi-companion/actions/runs/47527460518)
- 기록 후보와 제품의 공통 조상은 c8cdae12다. 별도 복제본에서 docs/conversation/README.md 한 곳의 양쪽 인덱스를 모두 보존했다. 16개 상대 링크가 존재하고 기록 파일 6개는 원본 blob과 일치한다. 제품 PR 병합 후 당시 main을 다시 반영해야 한다. 원격 기록 브랜치와 기기는 변경하지 않았다.
