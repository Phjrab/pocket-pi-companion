# C1. 페르소나 프롬프트 v2

1차 지시서 [T4](../T4-persona-prompt-v2.md)를 이어받는다. T3(#5)에서 추가된 `text_chat.sensor_block`을 함께 고려한다.

```
브랜치 feat/persona-prompt-v2 (integrate/desk-mate-web-20261129, #2~#5 병합 후).
대상: software/pocket_pi/config/personas.json, software/pocket_pi/dialogue.py, software/pocket_pi/chat_provider.py,
      software/pocket_pi/device_facts.py, 관련 테스트,
      software/docs/verification/persona-quality-20261125 의 평가 스크립트,
      software/scripts/evaluate_sensor_grounding.py (#5에서 추가됨)

배경 (기준 측정 software/docs/verification/stage-20261125/dialogue/BASELINE_REVIEW.md):
- 치이카와 답변 7개 중 6개가 같은 문장이었다.
- 센서값이 입력에 없는데 하치와레가 "22℃·50%"를 지어냈다.
- 확인할 수 없는 소리나 화면을 확인했다고 답했다.
- system_prompt 앞부분이 긴 영어 안전 문구라 Pi CPU에서 프롬프트 처리 시간이 길다.
  short-system-core.json 실험에서는 짧은 시스템 프롬프트가 35/35를 통과했다.

할 일:
1. 공통 규칙을 짧은 한국어 1블록으로 통합한다. 반드시 들어갈 내용:
   - 관측 블록에 없는 센서값, 소리, 화면 내용은 모른다고 말한다
   - 사용자가 말하지 않은 사실을 기억한다고 하지 않는다
   - 답변 길이 상한
   캐릭터별 부분은 "성격 3줄 + 말버릇 3개 + 예시 대사 2개" 형식으로 통일한다.
   예시 대사는 원작 대사를 옮기지 말고 새로 쓴다.
2. 우사기는 런타임의 GBNF 문법(USAGI_REPLY_GRAMMAR)으로 외침만 허용하는 구조를 유지한다. 문법과 감정 선택 동작은 바꾸지 않는다.
3. llama-server 요청 파라미터를 설정값으로 노출한다:
   temperature, top_p, top_k, min_p, repeat_penalty, presence_penalty.
   기본값은 Qwen3 non-thinking 권장값(temperature 0.7, top_p 0.8, top_k 20, min_p 0)에서 시작하고, 설정 위치와 기본값을 문서에 적는다.
4. 반복 방지: 같은 캐릭터의 최근 답변 n개(기본 5)와 완전 일치하거나 문자 3-gram Jaccard 유사도가 0.8 이상이면 1회만 재생성한다.
   재생성 여부를 로그(개인 대화 내용 제외)에 남긴다.
5. sensor_block과의 관계를 정리한다:
   - 기본값을 켤지 결정하는 근거를 평가로 남긴다. 결정은 사람이 하므로 기본값은 꺼진 채로 둔다.
   - 새 공통 규칙이 sensor_block의 "관측 없음" 표기와 같은 용어를 쓰게 한다.
6. 평가 하네스:
   - persona-quality 기준 질문 세트에 지표를 추가한다: 반복률, 평균 길이, 센서/관찰 환각 건수, 첫 토큰 시간, 전체 시간.
   - 비교 조합 4가지: (현재 프롬프트 / v2) × (sensor_block 꺼짐 / 켜짐)
   - 실모델 없이 도는 단위 테스트를 만든다: 지표 계산, 재생성 로직, 프롬프트 조립, 파라미터 전달을 가짜 응답 서버로 검사.
   - 실모델 비교: 이 환경에서 llama.cpp와 Qwen3-1.7B Q4_K_M을 받아 CPU로 돌릴 수 있으면 직접 측정해 docs에 표로 남긴다.
     안 되면 Pi에서 실행할 명령(서비스 이름 pocket-pi-demo-local-*, llama-server :18080)과 결과 표 양식을 문서화하고
     "남은 일"에 적는다.

완료 조건:
- 4가지 조합 비교 표(실측 또는 측정 대기 표시)
- 프롬프트 토큰 수 전/후 (토크나이저로 계산)
- 기존 대화 관련 테스트 통과
```
