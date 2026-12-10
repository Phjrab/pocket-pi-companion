# Pocket Pi 소프트웨어 테스트

아래 명령은 저장소 루트에서 실행한다. Python 3.11 이상과 Node.js 24를 사용한다.

## Python 회귀

```sh
python -m venv .venv
. .venv/bin/activate
python -m pip install -e './software[web]'
(cd software && python -m unittest discover -s tests -v)
```

`software`를 작업 디렉터리로 사용하면 `scripts.demo_ready`를 포함한 저장소의 로컬 스크립트가 검색된다. Windows PowerShell에서는 다음 명령을 실행한다.

```powershell
python -m venv .venv
$pocketPython = (Resolve-Path '.venv\Scripts\python.exe').Path
& $pocketPython -m pip install -e './software[web]'
Push-Location software
try {
    & $pocketPython -m unittest discover -s tests -v
} finally {
    Pop-Location
}
```

전체 회귀의 권한·프로세스·X11 관련 검사는 Linux에서 실행한다. Debian/Ubuntu에서 Tk가 없는 경우 `python3-tk`, 가상 X 화면이 필요한 경우 `xvfb`와 `xauth`를 설치한다. 가상 화면으로 실행할 때는 `(cd software && xvfb-run -a python -m unittest discover -s tests -v)`를 사용한다.

`test_web_characters.py`의 `test_all_originals_are_verified_and_served_byte_for_byte`, `test_tampered_installation_can_retry_after_repair`는 검증된 원작자 ZIP이 필요하다. `POCKET_PI_ORIGINAL_ASCII_ZIP`에 로컬 ZIP 경로를 설정하면 두 검사도 실행된다. 원본 렌더 브라우저 검사에는 별도로 검증된 설치 디렉터리인 `POCKET_ORIGINALS_ROOT`를 설정한다.

## Node 단위 테스트

```sh
node --test software/tests/*.mjs
node --test software/tests/test_*.cjs
```

`reference_animation.mjs`는 실제 원본용 Pocket 런타임과 브리지를 임시 ES 모듈 디렉터리로 준비하고 실행 후 정리한다. 수동 CI는 이 두 파일 패턴을 한 단계에서 실행한다. 독립 브라우저 실행기는 `*_browser.cjs`, `browser/`, Python 브라우저 스크립트에 있다.

## Chromium과 Playwright

```sh
npm install --no-save --package-lock=false playwright
npx playwright install --with-deps chromium
export PYTHON="$PWD/.venv/bin/python"
export POCKET_BROWSER_LOGS=/tmp/pocket-pi-browser
node software/tests/web_hand_model_browser.cjs "$POCKET_BROWSER_LOGS/hand"
node software/tests/web_ui_browser.cjs
node software/tests/web_environment_study_browser.cjs "$POCKET_BROWSER_LOGS/environment"
node software/tests/browser/web_study_browser.mjs
```

Windows에서는 `--with-deps`를 생략할 수 있다. 의존성을 별도 폴더에 설치했다면 `PLAYWRIGHT_MODULE`에 Playwright 모듈 경로를, 브라우저 저장 경로를 따로 쓰면 `PLAYWRIGHT_BROWSERS_PATH`를 지정한다. 설치된 Chrome을 사용하려면 `CHROME_BIN`을 지정한다. `web_ui_browser.cjs`에는 브라우저 실행 파일을 첫 번째 위치 인자로 전달할 수도 있다. Windows `PYTHON`은 `.venv\Scripts\python.exe`의 절대 경로다.

손 모델 테스트는 자체 루프백 Flask 앱과 [손 사진 픽스처](fixtures/README.md)로 Desk Mate 로봇의 실제 집기·이동·놓기를 검사한다. 별도 기준 소스에서 동일 검사를 실행하려면 `POCKET_TEST_SOURCE`에 `software/`를 포함하는 기준 checkout 또는 아카이브 디렉터리를 지정한다. 원본 캐릭터도 검사하려면 `POCKET_HAND_TEST_ORIGINAL=1`과 `POCKET_ORIGINALS_ROOT`를 지정한다. 이미 기동한 테스트용 앱에는 `node software/tests/web_hand_model_browser.cjs http://127.0.0.1:PORT OUTPUT_DIR`로 연결한다. 과거 네 인자 호출 `ORIGIN PALM PINCH OUTPUT_DIR`도 이전 사진 정렬 방식으로 작동한다.

## Pi에서 실제 카메라 확인

```sh
python -m pocket_pi.web.application --devices none --port 8802
```

별도 Chromium 프로필로 `http://127.0.0.1:8802/`를 열고 손 추적을 켠다. C920으로 커서 추적, 캐릭터 집기·이동·놓기, 손 추적을 끈 뒤 카메라 종료, HDMI 해상도에서의 손동작 안내를 확인한다.
