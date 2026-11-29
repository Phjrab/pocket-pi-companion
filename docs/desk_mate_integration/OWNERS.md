# 통합 체크아웃의 단일 수정자
모두 D:/1/pocket-pi-integration에서 작업한다. 원본 읽기 경로는 D:/1/desk-mate다. Git 변경은 M0만 한다. 아래 디렉터리 패턴은 그 안의 모든 파일을 같은 담당자에게 배정한다. 추가 경로가 필요하면 자신의 handoff에 요청한다.

| 담당 | 파일 |
|---|---|
| M0 | web/application.py, web/state.py, web/__init__.py, software/pyproject.toml, 이 폴더의 PLAN·OWNERS·CONTRACTS·RUNBOOK·SOURCE_IMPORTS, software/tests/test_web_state.py |
| M1 | web/templates/index.html, web/static/ui/**, software/tests/web_ui* |
| M2 | web/characters.py, web/static/characters/**, software/tests/test_web_characters*.py, software/tests/web_characters* |
| M3 | web/companion.py, web/companion_voice.py, software/tests/test_web_companion*.py |
| M4 | web/study.py, web/study_provider.py, web/camera.py, web/static/study/**, software/tests/test_web_study*.py, software/tests/web_study* |
| M5 | web/devices.py, web/hardware/**, web/static/tools/**, software/tests/test_web_devices*.py, software/tests/web_tools* |
| M6 | software/tests/test_web_integration*.py, software/tests/web_integration*, software/scripts/verify_web_integration*, docs/desk_mate_integration/VALIDATION.md |
각 담당은 handoffs/M번호.md도 단독 수정한다. web/는 software/pocket_pi/web/이다. 기존 Python·원본 runtime은 읽어 재사용한다. 기존 파일을 바꿔야 하면 M0에 요청한다. 실기 사용은 M0가 직렬 배정한다.
