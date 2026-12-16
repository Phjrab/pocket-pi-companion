# T6. RTX 3060 LoRA 학습 및 Pi 배포

전달 방식: 이 저장소에서 데이터셋과 학습 스크립트를 묶음(zip)으로 만들고, Google Drive에 올려 학습 PC로 전달한다.
학습 PC에서는 저장소를 받지 않고 묶음만 풀어서 실행한다. 학습 결과도 Drive에 올려 Pi 배포 쪽으로 돌려보낸다.

```
브랜치 feat/persona-lora. training/persona/ 아래. 아래 스크립트는 T5의 make_bundle.py 가 묶음에 넣는다.
모든 스크립트는 저장소 import 없이 묶음 폴더 안에서 단독 실행되어야 한다 (pocket_pi 패키지 의존 금지).

0. check_env.py: 학습 PC 점검. GPU 이름·VRAM, CUDA·드라이버, torch CUDA 사용 가능 여부, bf16 지원,
   디스크 여유(20GB 이상 권장), Python 버전을 출력하고 문제 시 해결 안내를 한국어로 표시.
   OS가 Windows 네이티브인지 WSL2/Linux 인지 감지해서 README_TRAIN.md 의 해당 절을 안내.
1. requirements.txt: unsloth 및 학습·변환에 필요한 패키지를 버전 고정. 설치 명령은 README_TRAIN.md 에.
2. train_lora.py (Unsloth): 베이스 Qwen3-1.7B(현재 Pi 배포 모델과 동일 계열), non-thinking 템플릿,
   assistant 토큰만 loss. 시작값: LoRA r=16, alpha=32, dropout 0, lr 2e-4, epoch 2–3, max_seq_len 1024,
   batch 4 × grad_accum 4, bf16. 일반 한국어 대화 데이터를 20–30% 섞는 옵션(망각 방지, 기본 꺼짐).
   설정은 config.yaml 한 파일로. 베이스 모델은 첫 실행 때 Hugging Face에서 내려받는다.
   GPU 메모리 최대 사용량, 학습 시간, loss 곡선을 outputs/train_log.json 에 남긴다. 중단 후 재개 지원.
3. eval.py: data/heldout.jsonl + 묶음에 포함된 persona-quality 질문 세트로 베이스 vs LoRA 비교
   (반복률, 센서/관찰 환각 건수, 평균 길이, 기억 회상, 블라인드 A/B 사람 평가용 CSV). 결과는 outputs/eval/.
4. export_gguf.sh: (a) LoRA 병합 → GGUF 변환 → Q4_K_M 양자화, (b) 병합 없이 LoRA GGUF 어댑터 변환
   (llama-server --lora 로드용). 필요한 llama.cpp 변환 도구는 스크립트가 지정 버전으로 내려받는다.
5. 학습 결과 묶음: outputs/ 를 persona-lora-result-YYYYMMDD.zip 으로 압축하는 명령을 README_TRAIN.md 에 포함.
   내용: GGUF(병합 Q4_K_M 및/또는 LoRA 어댑터), train_log.json, eval/, config.yaml, 입력 묶음의 manifest.json 사본,
   각 GGUF의 SHA-256. 이 zip을 Drive에 올리면 Pi 배포를 진행한다.
6. README_TRAIN.md: 학습 PC 절차를 순서대로. 압축 해제 → check_env.py → 설치 → train → eval → export → 결과 zip.
   Windows는 WSL2 Ubuntu 경로를 기본으로, 네이티브 Windows는 대안으로 적는다. 각 단계 예상 시간과 흔한 오류(OOM 시 batch 감소 등).
7. Pi 배포 문서(docs/ 아래): 결과 zip의 SHA-256 확인 → Pi로 복사 → 기존 서비스 정의(pocket-pi-demo-local-*.service)의
   모델 경로만 바꿔 재시작 → 지연(첫 토큰/전체)과 대화 샘플 확인 → 롤백 절차(기존 Qwen3-1.7B-Q4_K_M 경로로 복귀).

테스트: 저장소 CI에서는 GPU 없이 돌 수 있는 부분만 검사한다 (JSONL 스키마, config 파싱, make_bundle 재현성, manifest 해시).
```

작업 지시서 목록: [README](README.md)
