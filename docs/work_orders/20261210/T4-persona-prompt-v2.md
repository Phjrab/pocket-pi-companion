# T4. 대화 품질: 파인튜닝 전에 할 것 (저비용)

```
브랜치 feat/persona-prompt-v2.
대상: software/pocket_pi/config/personas.json, software/pocket_pi/dialogue.py, 관련 테스트,
      software/docs/verification/persona-quality-20261125 의 평가 스크립트.

1. system_prompt 앞부분의 영어 안전 문구를 짧은 한국어 공통 규칙 1블록으로 통합하고,
   캐릭터별 부분은 "성격 3줄 + 말버릇 3개 + 예시 대사 2개" 형식으로 통일.
   (short-system-core.json 실험에서 짧은 시스템 프롬프트가 35/35를 통과한 결과를 근거로 함)
2. llama-server 요청 파라미터를 설정값으로 노출: temperature, top_p, top_k, min_p, repeat_penalty, presence_penalty.
   기본값은 Qwen3 non-thinking 권장값(0.7/0.8/20/0)에서 시작.
3. 같은 캐릭터의 최근 답변 n개와 완전 일치하거나 유사도(문자 3-gram Jaccard) 0.8 이상이면 1회 재생성.
   (기준 측정에서 치이카와 7개 답변 중 6개가 동일했던 문제)
4. 평가 하네스에 지표 추가: 반복률, 평균 길이, 센서/관찰 환각 건수, 첫 토큰 시간과 전체 시간.
   기준(현재 main 프롬프트)과 v2를 같은 질문 세트로 비교한 표를 docs에 남긴다.
```

작업 지시서 목록: [README](README.md)
