# T0. CI 복구 (모든 작업의 전제)

```
저장소 Phjrab/pocket-pi-companion, 브랜치 integrate/desk-mate-web-20261129에서 새 브랜치 fix/ci-green 을 만든다.

배경: docs/maintenance/branch-cleanup-20261205.md(브랜치 chore/branch-consolidation-20261205)에 따르면
.github/workflows/software-tests.yml CI가 Python 3.11/3.13에서 438개 중 실패 12, 오류 8이다.
오류 8개는 CI 환경에 Flask가 없어 웹 테스트 모듈 import가 실패한 것이고,
실패 12개는 캐릭터·HDMI 메뉴/테마, 대화 처리 기대값이 현재 구현과 어긋난 것이다.

할 일:
1. software/pyproject.toml에 웹 의존성(Flask 등 web/ 패키지가 실제 import하는 것)을 optional extra "web"으로 선언하고 CI가 pip install -e "software[web]" 하도록 수정.
2. 남은 실패 12개를 하나씩 분류: (a) 구현이 맞고 테스트가 낡음 → 테스트 수정, (b) 구현 회귀 → 구현 수정.
   각 판단 근거를 PR 설명에 표로 남긴다. 테스트를 skip/삭제해서 통과시키지 않는다.
3. 로컬에서 python -m unittest discover -s software/tests 와 동일 조건으로 녹색 확인.

완료 조건: CI 두 버전 모두 실패/오류 0. skip 수는 기존 5개에서 늘지 않음.
```

작업 지시서 목록: [README](README.md)
