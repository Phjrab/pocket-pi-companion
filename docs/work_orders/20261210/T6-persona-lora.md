# T6. RTX 3060 LoRA 학습 및 Pi 배포

```
브랜치 feat/persona-lora. training/persona/ 아래.

1. train_lora.py (Unsloth 사용): 베이스 Qwen3-1.7B(현재 Pi 배포 모델과 동일 계열), non-thinking 템플릿,
   assistant 토큰만 loss. 시작값: LoRA r=16, alpha=32, dropout 0, lr 2e-4, epoch 2–3, max_seq_len 1024,
   batch 4 × grad_accum 4, bf16. 일반 한국어 대화 데이터를 20–30% 섞는 옵션(망각 방지).
   GPU 메모리 사용량과 학습 시간을 로그로 남긴다.
2. eval.py: heldout + persona-quality 기존 질문 세트로 베이스 vs LoRA 비교
   (반복률, 환각 건수, 길이, 기억 회상, 블라인드 A/B 사람 평가용 CSV 출력).
3. export.sh: (a) LoRA 병합 → GGUF 변환 → Q4_K_M 양자화, (b) 병합 없이 LoRA GGUF 어댑터로 변환해
   llama-server 의 --lora 로 로드하는 방식, 두 경로를 모두 지원. Pi에서 지연(첫 토큰/전체)을 비교하는 명령을 문서화.
4. 배포는 기존 서비스 정의(pocket-pi-demo-local-*.service)의 모델 경로만 바꾸는 방식으로, 롤백 절차 포함.
```

작업 지시서 목록: [README](README.md)
