# T5. 캐릭터 데이터셋 구축 도구

```
브랜치 feat/persona-dataset. 새 디렉터리 training/persona/ (Pi 런타임 패키지와 분리, 저장소에는 원천 텍스트 대신 내가 쓴 요약만 커밋).

1. training/persona/sheets/{chiikawa,hachiware,usagi}.yaml 스키마 정의:
   성격, 말투 규칙(어미, 감탄사, 금지 표현), 좋아하는 것/싫어하는 것, 관계, 자주 하는 반응, 출처 URL 목록, 내가 작성했다는 표시.
   (원문 대사 복붙 금지 — 시트는 내가 읽고 요약해서 채운다. 도구는 빈 템플릿과 검증기만 만든다.)
2. training/persona/situations.yaml: 상황 카테고리별 사용자 발화 시드
   (일상 인사, 고민 상담, 기쁜 소식, 지식 질문, 센서 질문(관측 있음/없음), 장치 능력 질문(카메라·마이크 확인 요청),
    기억 회상(앞 턴에 알려준 정보/안 알려준 정보), 다른 캐릭터 이야기, 부적절 요청). 카테고리당 최소 20개.
3. training/persona/generate.py: 시트 + 상황 + 런타임과 동일한 짧은 system prompt로
   교사 모델(OpenAI API, 키는 환경변수)에서 후보 답변 k=4개 생성 → JSONL 후보 파일.
   센서 질문은 "관측 블록 있음/없음" 두 버전을 모두 만든다.
4. training/persona/review.py: 터미널(또는 간단한 로컬 웹)에서 후보를 보고 1개 선택/수정/전부 거절,
   결과를 ChatML messages JSONL(train/val/heldout 80/10/10, 상황 단위로 분할해서 누수 방지)로 저장.
5. 우사기는 런타임에서 GBNF 문법(USAGI_REPLY_GRAMMAR)으로 외침만 허용하므로 데이터셋 대상에서 제외하거나
   감정 라벨 선택 데이터만 만든다.
6. training/persona/make_bundle.py: 학습 PC로 넘길 독립 실행 묶음을 만든다.
   학습은 저장소가 없는 별도 PC(RTX 3060)에서 진행하고, 묶음은 Google Drive로 전달한다.
   출력: dist/persona-train-bundle-YYYYMMDD.zip, 내용은 다음과 같다.
     data/train.jsonl, data/val.jsonl, data/heldout.jsonl
     eval/persona-quality 기존 질문 세트 사본
     train_lora.py, eval.py, export_gguf.sh, check_env.py, requirements.txt (T6에서 작성)
     README_TRAIN.md   학습 PC에서 따라 할 한국어 절차
     manifest.json     생성 시각, 저장소 커밋, 파일별 SHA-256, 캐릭터·카테고리별 샘플 수, system prompt 해시
   - 묶음에는 API 키, .env, 원천 웹 문서(나무위키 등) 원문, 교사 모델 후보 원본(candidates)을 넣지 않는다.
   - 같은 입력이면 같은 zip이 나오도록 파일 순서와 타임스탬프를 고정한다.
   - dist/ 는 .gitignore 에 추가한다. 데이터셋 JSONL과 zip은 저장소에 커밋하지 않는다.
```

작업 지시서 목록: [README](README.md)
