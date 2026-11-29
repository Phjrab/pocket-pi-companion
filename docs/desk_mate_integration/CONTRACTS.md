# 웹 후보 공통 계약
Python 3.11+, Flask application factory pocket_pi.web.application.create_app(config=None). 설정은 Flask 대문자 키다. M0가 app.config를 구성한다. 네 모듈 characters, companion, study, devices는 register(app, desk) 함수를 각각 제공한다. 이 순서 중 devices를 먼저 초기화한다. 서버 하나당 장치 소유자는 하나다. 장치 기본은 none, 명시적으로 fake/replay/live를 선택한다. import에는 장치 점유나 네트워크 호출이 없다.

## 세션과 상태
메인 무대는 `stage_character` 한 개와 `theme` 한 개를 선택한다. Pocket 3종을 선택하면 `character_id`도 함께 바뀐다. Desk Mate 7종은 직전 Pocket 캐릭터의 대화·음성·기억을 사용한다. 어느 무대 캐릭터로든 전환하면 이전 세대의 요청·장치 이벤트가 무효화된다. 기존 호출자가 `character_id`만 보내도 그 Pocket 캐릭터로 무대가 전환된다.

새 웹 세션의 기본 배경은 `auto`다. 상태 응답의 `local_period`는 Pi 현지 시계 기준 06:00–10:59 `morning`, 11:00–17:59 `day`, 그 밖의 시간 `evening`이다. 고정 배경으로 `classic`, `attic`, `garden`, `seaside`, `christmas`, `neutral`, `morning`, `evening`, `evergreen`(Desk Mate 트리), `tree`(스노우볼)를 지원한다. 시간대와 배경 변경은 대화 세대를 바꾸지 않는다.

M0의 desk는 프로세스당 한 객체다. Flask 요청 중 desk.session_id()는 서버 서명 cookie에 연결된 session_id 문자열을 돌려준다. GET /api/state → JSON {session_id,character_id,generation,theme,animation,activity,emotion,actionId,inputEpoch}. POST /api/state JSON은 character_id/theme/animation의 부분 변경이다. 캐릭터 교체 시 generation 증가, activity는 idle. 세션 닫기는 POST /api/session/close. POST는 같은 origin JSON이다. 일반 선택은 chiikawa/hachiware/usagi. 메인과 도구는 같은 세션. 요청 중 얻은 sid와 generation을 백그라운드 작업에 명시 전달한다.
- desk.snapshot(sid) → dict 복사. desk.apply(sid, generation, **fields) → bool, 허용 필드 activity/emotion/actionId. 원자적 부수효과에는 desk.when_current(sid,generation,callback) → bool. callback은 빨리 끝나야 한다. lock 안에서 외부 호출 금지.
- desk.on_invalidate(callback)에서 callback(sid, old_generation)은 캐릭터 전환/세션 종료시 호출. desk.on_close(callback)에서 callback()은 서버 종료시 호출. 모듈은 자기 작업 제거/취소를 담당. 같은 캐릭터 내 개별 요청 취소는 모듈 자체 token으로 무효화. 세션 전환과 별도로 역할별 제한된 요청 캐시 사용.
- desk.observations() → Pocket device_facts가 받는 관측 사전. M5가 desk.set_observation_reader(fn)로 등록. desk.audio_lock은 음성 재생·음악의 공용 비재진입 threading.Lock. 장시간 무한 블로킹 금지.

## 패널과 HTTP
- 상태 응답의 `reaction`은 대기 중 표시할 Pocket 센서 반응 문구 또는 null이다. `desk.apply`는 이 필드도 받는다. 활동 변경과 캐릭터 전환은 이전 문구를 지운다. 장치 서비스가 같은 세션과 세대에서 반응의 만료를 관리한다.
- M1이 메인 HTML과 module bootstrap을 갖는다. ES 모듈 /static/characters/stage.mjs 의 mountStage(element) → {update(state),pause(bool),destroy()}. study/study.mjs 와 tools/tools.mjs 에서는 mountStudy(element, context), mountTools(element, context) → {open(tool?),close(),destroy()}. context={getState:()=> latest state, mountStage, refresh:()=>Promise}. 모듈은 같은 origin만 호출. 작은 무대는 필요할 때만 mount하거나 보이는 메인 무대 재사용. 시험·의존성 주입은 각 담당자가 handoff에 기록. 세부 계약 변경은 M0와 조정.
- M3 POST /api/companion/text, /api/companion/voice: {request_id,generation,text?}, 완료 시 {reply,request_id,...}, 오류 {error}. POST /api/companion/cancel {request_id,generation}. GET /api/companion/history → {messages:[{role,content}]}. 완성 검증 전에는 표시·기억·합성 금지. 캐릭터별 bounded 대화. POCKET_PROFILE 설정 경로로 기존 프로필 읽되 로컬만 허용한다. Study 실패·장애 fallback 금지.
- Study API는 /api/study/ 아래만. 준비·미리보기는 로컬, 새 문제/후속 질문 명시 제출만 외부. M4가 상세 endpoint, problem_id, request_id, 취소, 중복 방지, stream 단말을 handoff에 명시. 앱 설정 STUDY_API_KEY/STUDY_MODEL은 서버에만. 카메라는 CAMERA_DEVICE가 있을 때 명시 preview에서만 열고 해제.
- M5는 /api/devices/ 아래, GET /api/devices/status. DEVICE_MODE, REPLAY_PATH, DEVICE_PROFILE 앱 설정. 패널 open(tool) 값 timer/calculator/keypad/games/drawing/music/sensors. M1은 공부 도구에서 mountStudy를 사용. 버튼 입력으로 공부 도구를 여는 이벤트는 M5와 M1 handoff로 계약.
- M2는 ORIGINALS_ROOT 설정과 기존 Pocket 원본 검증 경로를 사용. 원본을 Git에 추가하지 않는다. M1은 unavailable을 실제 오류로 표시한다. M2/M3/M5의 자원 소유자는 종료 때 desk.on_close로 정리한다. 사용자 문자열은 textContent/안전한 수식 렌더러 사용.
- 모든 역할은 사용한 Desk Mate 파일·대상·수정 이유를 자신의 handoff에 적어 M0가 SOURCE_IMPORTS에 모은다. 브라우저 카메라나 외부 생성 호출을 자동 실행하지 않는다.
