# Pocket Pi 한국어 페르소나 데이터 검수

맥북에서 치이카와·하치와레의 짧은 한국어 대화와 우사기의 외침 조합을 작성하고 사람이 채택한다. 비영리 개인 프로젝트다. 나무위키 기여자 표기와 CC BY-NC-SA 2.0 KR, 자료별 확인 범위는 [시트 출처](sheets/README.md)에 정리했다. 예시는 새로 썼다. 원작 대사나 웹 원문, 실제 사용자 대화, 인증 정보는 넣지 않는다.

## 1. 시트 확인 · 약 10–20분

[기존 설정과의 차이 및 확인 목록](sheets/README.md)을 보고 [치이카와](sheets/chiikawa.yaml), [하치와레](sheets/hachiware.yaml), [우사기](sheets/usagi.yaml)를 확인한다. 원작 특징과 기기용 한국어 각색을 구별한다. 확인한 사람이 각 시트 첫 줄의 확인 상태를 바꾼다. 시트는 문체와 금지어, 단위 외침의 조사 근거를 확인할 때 쓴다.

우사기는 [어휘 JSON](../../software/pocket_pi/config/usagi_vocab.json)에서 우나·우라·야하·푸르르르·우라라를 활성화했다. 하아·후응은 어감 확인 전이라 꺼 두었다. [문법 검증 절차](../../software/docs/CHARACTER_PERSONAS.md)를 참고해 사용 여부를 정한다. 변경할 때는 시트의 조사 기록과 어휘 JSON을 함께 갱신하고 검수 서버를 다시 실행한다.

저장소 루트에서 Python 3.11 이상으로 처음 한 번 설치한다. 다음에 다시 열 때는 가상환경만 활성화한다.

```sh
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e ./software -r training/persona/requirements-review.txt
python training/persona/validate_sheets.py
python -m unittest discover -s training/persona/tests
```

## 2. Codex가 시험 후보 작성 · 두 배치 약 5–15분

```sh
cd training/persona
python prepare_batches.py
python check_batch.py
```

이하 모든 명령은 이 폴더 기준이다. 준비 명령은 [시드](situations.yaml) 9종 각 50개에서 센서와 기억 문항을 두 가지로 만들어 캐릭터당 550항목을 배정한다. 작성 가능한 최대 분량이다. [설정](dataset.yaml) 기본값으로 25항목씩 총 66개의 작업지를 만든다. 001–044 중 홀수는 치이카와, 짝수는 같은 상황의 하치와레다. 045–066은 우사기다. 번호 순서와 관계없이 필요한 캐릭터의 배치를 선택할 수 있다. 작성된 작업지는 보존한다. 이미 배정된 문항이나 프롬프트가 바뀌면 덮어쓰기를 멈춘다. 작업 중 설정을 바꿔야 하면 먼저 서버를 종료하고 기존 work 폴더를 따로 보관한다.

Codex가 work/batches/001.todo.jsonl의 순서대로 시트와 각 system, user, observation, history를 읽고 항목마다 반응이 다른 후보 세 개를 직접 쓴다. API 키나 교사 모델 호출은 없다. 같은 번호의 001.done.jsonl에는 다음 구조로 한 줄씩 쓴다.

```json
{"id":"chiikawa-greeting-001-none","candidates":["아, 왔구나… 반가워.","어서 와. 오늘은 어땠어?","헤헤, 이제 같이 좀 쉬자."]}
```

- C1 일반 대화용 system은 런타임의 persona_prompt와 observation_block으로 조립한다. 실제 기기에서 직접 센서 질문·회상은 규칙 응답으로 처리되거나 지식 질문이 설명 경로로 갈 수 있다. 이 데이터는 C1 캐릭터 대화가 해당 상황을 받았을 때를 연습한다. 런타임의 분기와 설정은 그대로 유지한다.
- 센서값은 합성이다. 처음 두 종류의 질문은 C1의 26 °C, 습도 55%, 상대 밝기 40%를 사용하고 이후 문항은 수치를 바꾼다. 치이카와와 하치와레는 관측이 없으면 모른다고 말한다. 기억은 앞선 사용자 발화가 있을 때에만 회상한다.
- 우사기의 학습용 답변은 센서·회상 문항에서도 외침으로만 반응한다. 사실을 설명하는 기기 경로는 그대로 유지한다. 각 후보는 활성 외침 1~3개로 구성하며 구분자와 끝 부호를 포함해 기본 16자까지 허용한다. 공백 또는 쉼표 뒤 공백으로 연결한다. 항목마다 반응 방향이 다른 세 가지 조합을 쓴다. 구분자만 바꾼 후보는 중복 처리한다. 후보와 사람이 수정한 답변 모두 런타임 is_usagi_call 검사를 통과해야 한다.
- 우사기 배치의 progress.json 내 diversity에서 문법을 통과한 수(valid), 서로 다른 조합 수(unique), 고정 발성 수(authored), 새 조합 수(new)를 확인한다. only_authored가 true이면 기존 15개만 쓰였으므로 후보를 재검토한다.
- 한 배치를 쓸 때마다 check_batch.py를 실행한다. work/progress.json에서 done은 건너뛰고 failed의 후보 번호와 사유, invalid의 파일 형식 오류를 수정한다. 검사기는 전체를 다시 확인해 배치 간 중복과 변경도 잡는다. 검사에 통과한 배치만 work/checked.jsonl에 반영한다.
- 후보 수와 순서, 길이(기본 96자), 문장 수, 금지 표현, 같은 캐릭터의 문자 3-gram Jaccard 0.8 이상 중복을 확인한다. C1의 수치·단위 판정과 시청각 주장 검사를 사용한다. 수치가 다른 센서에 잘못 연결됐거나 말로 풀어 쓴 수치, 조건문·부정문, 잘못된 지식, 기억을 지어낸 사례는 사람이 확인한다.

**처음 두 배치 50항목을 작성한 시점에 멈춘다.** PR의 샘플을 보고 문장 길이·말투·사실성을 확인한 뒤 “계속”이라고 요청한다. 그 뒤에는 검수 결과에 따라 필요한 분량만 더 쓴다. 예를 들어 한 캐릭터에서 100개 중 80개를 채택했다면 남은 320개에 약 16배치가 필요하다. 추가 작성과 검수를 번갈아 진행해 목표에 도달하면 나머지 작업지는 비워 둔다.

## 3. 브라우저에서 검수 · 시험 50항목 약 10–20분

```sh
python review.py
```

[맥북에서 검수 열기](http://127.0.0.1:5055/) · 기본 포트가 사용 중이면 --port 5056으로 실행한다. 서버 한 개만 실행하고 종료할 때는 터미널에서 Ctrl+C를 누른다.

1. 사용자 발화와 센서 관측, 이전 대화를 읽는다. 필요하면 시스템 프롬프트를 펼친다.
2. 1·2·3은 즉시 채택한다. E는 첫 후보나 포커스한 후보를 편집기로 복사한다. 다른 후보 옆의 수정 버튼도 쓸 수 있다. 수정한 뒤 ‘수정 답변 채택’을 누른다. X는 해당 항목 전체를 거절한다.
3. 결정은 work/decisions.json에 즉시 저장된다. 다시 열면 첫 미검수 항목부터 이어진다. 화면에서 치이카와·하치와레는 각 400개와 카테고리당 최소 30개, 우사기는 250개와 카테고리당 최소 20개를 확인한다. 목표와 최소 수량은 dataset.yaml에서 조정한다. 검수한 원본을 변경하면 저장한 결정과 일치하지 않으므로 이전 파일을 복원한다.
4. 채택 답변은 work/data/ 아래 train.jsonl, val.jsonl, heldout.jsonl에 ChatML messages 형식으로 저장된다. 같은 상황의 세 캐릭터와 관측·기억 변형은 한 세트로 묶인다. 채택된 상황 수 기준 80/10/10으로 분배해 행 수 비율은 다를 수 있다. 검수가 진행되면 분할이 갱신된다.

## 4. 학습 묶음과 Drive · 검수 종료 후 약 1–5분

사용자가 “검수 끝”이라고 한 뒤 실행한다. [Ubuntu 학습 안내](README_TRAIN.md)와 학습·평가 도구가 함께 들어간다. 테스트는 임시 폴더에서 독립적으로 실행된다.

```sh
python check_batch.py
python make_bundle.py
(cd dist && shasum -a 256 -c persona-train-bundle-*.sha256)
```

작성된 배치의 검사 실패, 미검수, 빈 분할, 누락된 학습 파일은 생성을 막는다. 수량 미달은 경고한다. 묶음의 eval 폴더에는 우사기 문법(usagi.gbnf), 어휘(usagi_vocab.json), 독립 검증 모듈(usagi_calls.py)이 포함된다. manifest.json에는 파일별 SHA-256, 커밋, 캐릭터·카테고리별 수, 분할 수, 시스템 메시지 해시를 기록한다. 재현 가능한 생성 기준 시각과 파일명 날짜는 SOURCE_DATE_EPOCH 또는 현재 커밋의 UTC 시각이다. 같은 입력으로 다시 만들면 같은 ZIP을 얻는다.

Google Drive 데스크톱의 내 드라이브에 pocket-pi-persona 폴더를 만들고 dist의 ZIP, 같은 이름의 .sha256, manifest.json 세 파일만 복사한다. 동기화 폴더가 없으면 로컬 경로와 해시를 확인한다. work와 dist는 Git 추적에서 제외하며 시트와 검수 전 후보는 업로드하지 않는다. 이후 Ubuntu PC에서는 묶음의 README_TRAIN.md를 따라 학습하고 결과 ZIP을 Drive에 반환한다. Pi 연결이나 배포는 이 검수 절차에서 수행하지 않는다.

학습 PC에서 결과를 돌려받은 뒤에는 [Pi 배포와 롤백 절차](../../software/docs/PERSONA_LORA_DEPLOY.md)를 따른다.
