# C3. 브라우저 테스트 정비

T0·T1·T3 PR에서 "기존부터 실패" 또는 "확인 못 함"으로 남은 테스트들을 정리한다.

```
브랜치 fix/browser-tests (integrate/desk-mate-web-20261129, #2~#5 병합 후).
대상: software/tests/*.cjs, software/tests/*.mjs, 테스트 픽스처, CI 워크플로

1. web_hand_model_browser.cjs 를 저장소만으로 실행 가능하게 한다.
   - 현재 발표 폴더의 open-palm.png 가 필요한데, 저장소와 Pi 어디에도 없다(#4 PR 설명).
   - 라이선스가 분명한 손 사진(CC0 등, 출처와 라이선스를 픽스처 옆 README에 기록)을 software/tests/fixtures/ 에 넣는다.
     또는 합성 이미지를 쓴다.
   - 사진 정렬 상수를 그 픽스처에 맞게 다시 맞춘다.
   - 기준 커밋과 #4 적용 후 모두에서 잡기→이동→놓기가 통과해야 한다.
2. web_ui_browser.cjs: '공부 비서' 헤딩 대기에서 시간 초과가 난다(#5에서 base에도 있는 문제로 확인).
   원인을 찾아 고친다. UI 문구가 바뀐 것이면 테스트를 고치고, 화면이 안 뜨는 것이면 구현을 고친다. PR에 근거를 적는다.
3. web_environment_study_browser.cjs 의 environment 사례 실패(#4에서 base에도 있는 문제로 확인): 위와 같은 방식으로 처리한다.
4. reference_animation.mjs: tests/pocket-pi-reference-runtime.js 가 없어서 단독 실행 시 실패한다.
   그 파일을 생성하는 단계를 찾아 npm script 또는 테스트 내부 준비 단계로 만든다.
   node --test software/tests/*.mjs 한 줄로 모든 node 테스트가 돌아가게 한다.
5. 실행 방법 정리:
   - software/tests/README.md 에 Python, node, 브라우저(Playwright) 테스트 실행 명령과 필요한 준비를 적는다.
     (web extra, tkinter/xvfb, Playwright 브라우저 설치)
   - 비공개 원작 압축 파일이 필요해 skip되는 테스트(test_web_characters 2개)를 명시한다.
6. CI:
   - .github/workflows/software-tests.yml 에 node 단위 테스트 단계를 추가한다.
   - 트리거(workflow_dispatch 전용)는 바꾸지 않는다. 결제 문제가 해결되면 사람이 결정한다.

완료 조건: 위 4개 테스트가 로컬에서 통과(실행 로그 요약을 PR에 첨부). 스킵이나 삭제 없이 고친다.
```
