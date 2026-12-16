# Desk Mate에서 통합한 파일과 동작

공개 원본은 hh00oo/desk-mate의 main, 커밋 91dcd2fbd71ce93c349475621f3072604ff6adf5다. 아래 대상은 비공개 Pocket 체크아웃의 software/pocket_pi/web 아래 경로다. [Desk Mate 기준 트리](https://github.com/hh00oo/desk-mate/tree/91dcd2fbd71ce93c349475621f3072604ff6adf5)

| Desk Mate 원본 | 통합 대상 | 적용 내용 |
|---|---|---|
| templates/index.html, static/desk.css, static/desk.mjs | templates/index.html, static/ui/ | 도구 메뉴·입력·공부 흐름을 캐릭터 무대와 비모달 사이드 패널로 구성. 기존 Pocket 대화의 접기, 초안, 취소를 연결 |
| static/character-stage.mjs, static/character-model.mjs, static/winter-tree.mjs, static/character.mjs | static/characters/desk-mate/, stage.mjs, season-layout.mjs, exhibit-frame.mjs, characters.py | 같은 홈에서 원본 애니메이션 3종과 텍스트 ASCII 4종, Pocket 3종을 선택한다. 원본의 겨울 함수가 그리는 풍경 위에 공통 캐릭터 위치를 정의했다. 스노우볼은 유리 안쪽, 크리스마스 트리는 오른쪽 지면에서 움직이는 투영을 사용한다. |
| app.py, hardware.py, static/question-auto.mjs, static/question-ocr.mjs, static/math.mjs | study.py, study_provider.py, camera.py, static/study/ | 문제별 문맥, NDJSON 종료 판정, 로컬 미리보기·OCR, 별도의 명시적 제출. 카메라 핸들에 수명과 소유자를 지정 |
| static/vendor/katex-0.19.1.min.js, static/vendor/katex-LICENSE | static/study/vendor/ | 오프라인 수식 렌더링을 위해 JS와 라이선스를 함께 포함 |
| hardware.py, dht_reader.py | devices.py, hardware/profile.py, hardware/input.py, hardware/live.py, hardware/dht_worker.py | 핀·채널, 단위와 시각, 폴링, 장애와 해제를 공통 장치 서비스에 연결 |
| keypad.py, music.py, static/keypad.mjs, static/arithmetic.mjs | hardware/keypad.py, hardware/music.py, hardware/outputs.py, static/tools/ | 매트릭스 키패드, 피아노·게임·계산, 부저 재생과 음성 출력 조율 |
| oled.py, oled_art.py, static/drawing.mjs | hardware/frames.py, hardware/oled_art.py, hardware/outputs.py, static/tools/ | OLED 128×64 프레임, 로컬 그림·눈·트리와 LED 제어 |

Pocket 캐릭터의 출처와 검증은 기존 pocket_pi.original_ascii와 three_d_web의 런타임을 따른다. 원작자 ZIP·원본 3캐릭터 파일, 기기 음성 프로필, 모델, 시험 중 촬영 프레임·음성은 이번 변경에 추가하지 않는다. 자세한 동작 차이와 개별 검사는 [화면](handoffs/M1.md), [캐릭터](handoffs/M2.md), [공부](handoffs/M4.md), [장치](handoffs/M5.md)에 기록했다.
