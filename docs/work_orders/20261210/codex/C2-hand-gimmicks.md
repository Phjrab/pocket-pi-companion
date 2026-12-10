# C2. 손동작 기믹 추가

1차 지시서 [T2](../T2-hand-gimmicks.md)를 T1(#4) 결과에 맞게 고친 것이다.

```
브랜치 feat/hand-gimmicks (integrate/desk-mate-web-20261129, #2~#5 병합 후).
대상: software/pocket_pi/web/static/hand/*, software/pocket_pi/web/static/characters/stage.mjs,
      software/pocket_pi/web/devices.py, software/pocket_pi/web/hardware/outputs.py, 메뉴 관련 UI 모듈

T1(#4)에서 정해진 전제 (바꾸지 않는다):
- 설정은 hand/config.mjs 한 곳에 둔다. ?handdebug=1&handcfg=key:value 로만 덮어쓴다.
  새 임계값도 모두 여기에 추가한다.
- 제스처 판정은 필터 전 좌표를 쓴다. One Euro 필터는 그려지는 커서에만 적용한다.
- 판정은 프레임 수가 아니라 시간(ms) 기준이다.
- 기본 delegate는 CPU, 입력 폭은 320.
- 텔레메트리(?handdebug=1)가 꺼져 있을 때 추가 오버헤드가 없어야 한다.

할 일:
1. hand/gestures.mjs (순수 함수 + node 단위 테스트):
   - wave: 손목 x 방향 전환 3회 이상 / 1.2초 이내, 손을 편 상태
   - poke: 검지만 편 상태로 캐릭터 위에서 300ms 정지
   - thumbs_up, v_sign, scissors 손 모양
   - shake_while_grabbed: 드래그 중 속도 부호가 1초 안에 4회 이상 바뀜
   - throw: 놓는 순간 최근 100ms 속도가 임계값 이상
   - high_five: 편 손바닥의 크기(손목–중지 MCP 거리)가 300ms 안에 40% 이상 커짐
   기존 제스처(잡기·드래그·쓰다듬기·주먹→펴기·메뉴 집기)와 겹치는 경우의 우선순위를 표로 정하고 테스트한다.
2. stage.mjs handReact 를 kind→emotion 표 기반으로 일반화하고, 캐릭터별로 override 할 수 있게 한다:
   - wave→happy (자는 중이면 깨어남)
   - poke→curious (5초 안에 3회 이상이면 frustrated 또는 shy)
   - thumbs_up→proud
   - shake_while_grabbed→worried
   - throw→감속하며 미끄러져 멈춘 뒤 surprised 또는 playful
   - high_five→excited
   새 애니메이션 에셋은 만들지 않는다. stage.mjs에 이미 있는 감정 목록만 쓴다.
   우사기는 기존 발성만 쓴다. handReact가 허용하는 activity 목록(idle/sleep/sleeping/touch) 정책은 유지한다.
3. 부저·LED 연동: high_five, thumbs_up 때 짧은 효과음과 LED 300ms 점등.
   - devices.py에 짧은 효과음 API를 추가한다.
   - 기존 music/tree 출력 큐(outputs.py)의 우선순위를 깨지 않는다.
   - 효과음이 너무 잦지 않게 최소 간격을 둔다(config).
   - 스피커는 쓰지 않는다(부저만).
4. 가위바위보 미니게임:
   - 메뉴에 항목을 추가한다.
   - 3-2-1 카운트를 화면과 부저로 한다.
   - 사용자 손 모양을 fist / palm / scissors 로 판정하고, 캐릭터는 무작위로 낸다.
   - 결과에 따라 감정을 표시한다: 캐릭터가 지면 sad/disappointed, 이기면 proud, 비기면 surprised.
   - OLED에 누적 점수를 표시한다.
   - 손이 인식되지 않으면 "다시" 처리한다.
5. 손이 2초 넘게 사라졌다가 다시 나타나면 캐릭터가 curious 반응을 보인다.
6. /selftest(#5)는 건드리지 않는다.

테스트:
- 각 제스처의 합성 랜드마크 시퀀스로 node 단위 테스트를 만든다.
- 기존 web_hand_* node 테스트, web_hand_gesture_browser.cjs, web_character_placement_browser.cjs 가 회귀 없이 통과해야 한다.
- 새 제스처가 ?handdebug=1 통계(갱신 간격 p50/p95)를 눈에 띄게 늘리지 않는지
  software/scripts/collect_hand_latency.cjs 로 전/후를 비교해 PR에 적는다.

문서: software/docs/INTERACTIONS.md 에 제스처표(동작, 판정 조건, 반응, 설정 키)를 추가한다.
사람 확인 체크리스트: 제스처별 실제 손 동작 인식률(10회 중 몇 회), 오인식(기존 제스처와의 혼동), 가위바위보 한 판 흐름.
```
