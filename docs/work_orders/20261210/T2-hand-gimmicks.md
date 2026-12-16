# T2. 손동작 상호작용 기믹 추가

현재 상호작용은 3가지뿐: 쓰다듬기(`pet` → affectionate), 주먹→펴기(`surprised`), 집기 드래그.
`stage.mjs` `handReact`는 `pet`/그 외 두 갈래만 처리한다. 캐릭터 감정 목록(`stage.mjs` 18–19행)에는
happy, excited, proud, grateful, affectionate, curious, playful, shy, surprised, worried, sad, disappointed,
frustrated, relieved, calm, sleepy 가 이미 있으므로 새 애니메이션 없이 매핑만으로 확장 가능한 것부터 한다.

```
브랜치 feat/hand-gimmicks (T1 머지 후 그 위에서 시작).
대상: software/pocket_pi/web/static/hand/*, software/pocket_pi/web/static/characters/stage.mjs

1. 제스처 인식기 확장 (hand/gestures.mjs 새 파일, 순수 함수 + 단위 테스트):
   - wave: 손목 x 방향 전환 3회 이상 / 1.2초 이내, 손 펼침 상태
   - poke: 검지만 펴짐(fingerPose 확장) + 캐릭터 위 300ms 정지
   - thumbs_up, v_sign, scissors(가위) 손 모양
   - shake_while_grabbed: 드래그 중 속도 부호가 1초 안에 4회 이상 바뀜
   - throw: 놓는 순간 최근 100ms 속도가 임계값 이상
   - high_five: 펼친 손바닥 크기(손목–중지 MCP 거리)가 300ms 안에 40% 이상 커짐
   임계값은 모두 설정 객체로 분리.

2. 반응 매핑 (stage.mjs handReact 를 kind→emotion 표 기반으로 일반화, 캐릭터별 override 가능):
   wave→happy(잠자는 상태면 깨어나기), poke→curious(5초 안에 3회 이상이면 frustrated/shy),
   thumbs_up→proud, shake_while_grabbed→worried(어지러움), throw→캐릭터가 감속하며 미끄러져 멈춘 뒤 surprised/playful,
   high_five→excited.
   handReact 허용 activity 목록(idle/sleep/sleeping/touch) 정책은 유지.

3. 하드웨어 출력 연동 (이미 있는 드라이버만 사용, 새 핀 없음):
   high_five / thumbs_up 시 부저 짧은 효과음 + LED 300ms 점등.
   devices.py 에 손동작 반응용 짧은 효과음 API를 추가하되 기존 music/tree 출력 큐(outputs.py)의 우선순위를 깨지 않는다.

4. 미니게임: 가위바위보
   - 메뉴에 "가위바위보" 항목 추가. 3-2-1 카운트(화면 + 부저), 사용자의 fist/palm/scissors 판정, 캐릭터는 무작위.
   - 결과에 따라 캐릭터 감정(이기면 sad/disappointed, 지면 proud, 비기면 surprised), OLED에 누적 점수 표시.

5. 손 인식 중 손이 사라졌다 나타날 때(2초 이상 부재 후 재등장) 캐릭터가 cursor 쪽을 보며 curious.

테스트: 각 제스처의 합성 랜드마크 시퀀스로 단위 테스트, 기존 브라우저 손동작 테스트 회귀 없음.
문서: software/docs/INTERACTIONS.md 에 제스처표(동작, 판정 조건, 반응) 추가.
```

작업 지시서 목록: [README](README.md)
