# Ubuntu에서 세 캐릭터의 Qwen3 LoRA 학습하기

저장소 없이 이 묶음만 사용한다. RTX 3060 한 장이 있는 Ubuntu x86_64 PC에서 아래 순서로 진행한다. CPU 점검과 실제 학습은 서로 다른 작업이다. 공개 모델과 패키지 다운로드에 인터넷이 필요하다. API 키와 비공개 데이터는 필요 없다. Pi에 접속하는 단계는 없다.

## 1. Ubuntu 준비와 입력 확인 · 약 5–30분

NVIDIA 드라이버, CUDA 12.8 툴킷과 호환되는 호스트 컴파일러를 준비한다. [NVIDIA의 Ubuntu 설치 안내](https://docs.nvidia.com/cuda/cuda-installation-guide-linux/)를 따른다. 드라이버와 툴킷은 별개다. 드라이버가 보이고 `nvcc`도 실행돼야 CUDA 빌드를 할 수 있다. 디스크 최소 20 GiB, 캐시·체크포인트·중간 모델까지 약 40 GiB 이상 여유를 권장한다. 병합에는 CPU 메모리도 필요하다.

Drive에서 받은 입력 ZIP과 .sha256을 한 폴더에 한 벌만 둔다. 신뢰하는 발신자가 알려 준 해시와 대조한다. 새 Bash에서 그 폴더로 이동한 뒤 실행한다. 이후 명령은 같은 셸과 압축을 푼 폴더에서 실행한다. 오류가 나면 원인을 해결하고 해당 단계부터 재개한다.

```bash
nvidia-smi
nvcc --version
sudo apt-get update
sudo apt-get install -y git cmake build-essential curl unzip libssl-dev python3-venv
df -h .
sha256sum -c persona-train-bundle-*.sha256 &&
  mkdir persona-run &&
  unzip -q persona-train-bundle-*.zip -d persona-run &&
  cd persona-run
python3 bundle.py verify
python3 check_env.py --preflight
```

`verify`는 설정 변경 전에 실행한다. zip 내부의 데이터와 도구를 manifest.json의 해시와 대조한다. 설정을 바꾼 뒤에는 원본 manifest를 수정하지 않는다. 다른 학습을 시작할 때에는 새 디렉터리에 다시 푼다.

## 2. Python 3.11과 패키지 · 약 10–40분

시스템에 Python 3.11이 있으면 `python3.11 -m venv .venv`로 시작한다. 없는 경우에만 다음 세 줄로 별도 Python을 설치한다.

```bash
python3 -m venv .bootstrap
.bootstrap/bin/python -m pip install uv==0.9.7
.bootstrap/bin/uv venv --python 3.11 --seed .venv
```

```bash
source .venv/bin/activate
python -m pip install --index-url https://download.pytorch.org/whl/cu128 torch==2.8.0 torchvision==0.23.0
python -m pip install -r requirements.txt
python -m pip check
python check_env.py
```

다시 셸을 열면 묶음 폴더에서 `source .venv/bin/activate`를 먼저 실행한다. 여러 GPU가 있으면 시작 전 `export CUDA_VISIBLE_DEVICES=0` 등으로 학습 장치를 한 장만 지정하고 확인한다. [PyTorch의 CUDA 설치 조합](https://pytorch.org/get-started/previous-versions/)을 참고한다.

## 3. 설정과 학습 · CPU 점검 약 1–5분, 실제 학습 약 20–120분 예상

`config.yaml`을 학습 전에 조정한다. 12 GB는 기본값을 사용한다. 8 GB라면 아래 첫 명령만 추가한다. 배치와 누적 횟수의 곱은 16이다. 토큰이 길면 잘라내지 않고 중단한다.

```bash
# 8 GB에서만 실행
sed -i 's/^batch_size: 4$/batch_size: 2/;s/^grad_accum: 4$/grad_accum: 8/;s/^max_seq_len: 1024$/max_seq_len: 768/' config.yaml
```

초기값은 r 16, alpha 32, dropout 0, 학습률 0.0002, 2 epoch, bf16이다. 모델은 [Qwen/Qwen3-1.7B](https://huggingface.co/Qwen/Qwen3-1.7B)의 고정 리비전이다. 처음에 토크나이저를 받고, 본 학습에서 가중치를 내려받아 Unsloth로 4비트 로드한다. non-thinking 프롬프트와 과거 대화는 문맥으로만 쓰고 마지막 답변과 종료 토큰에만 손실을 계산한다.

일반 한국어 대화 혼합은 기본 0이다. 원하는 경우 사용 권한이 있는 자체 대화를 data/general.jsonl에 한 줄당 한 개씩 train.jsonl과 같은 messages 구조로 넣는다. system, user, assistant 순서로 시작하며 여러 턴도 허용된다. `general_ratio`에 0.2~0.3을 지정하면 검증·평가 질문과 겹치는 마지막 질문을 제외하고 최종 학습 행 수의 해당 비율만큼 추출한다. 예를 들어 학습 834개에 0.25이면 일반 대화 278개가 필요하다.

```bash
python train_lora.py --dry-run
python train_lora.py
```

CPU 점검은 같은 토크나이저와 무작위 소형 Qwen3로 학습 자료 10개를 2스텝 실행한다. outputs/dry-run에만 기록한다. 본 학습의 outputs/train_log.json에서 loss, 검증 loss, 누적 시간, 최대 GPU 할당 바이트를 보고 outputs/adapter를 확인한다. 저장은 기본 10스텝마다 하며 최근 두 개를 유지한다. 중단되면 원래 설정과 데이터로 다음 명령을 실행한다.

```bash
python train_lora.py --resume
```

완료된 체크포인트가 하나도 없으면 새 폴더에서 시작한다. OOM이면 다른 GPU 작업을 종료하고 새 실험에서 batch_size를 절반으로, grad_accum을 두 배로 조정한다. bf16 검사 실패 시 드라이버·PyTorch를 먼저 확인하고 실제 미지원 GPU에만 bf16을 false로 설정해 fp16을 사용한다.

## 4. 변환 준비와 내보내기 · 첫 빌드 약 10–45분, 변환 약 3–15분

학습한 가중치를 llama-server에서 비교하려면 먼저 GGUF로 변환한다. 스크립트가 [llama.cpp b13132](https://github.com/ggml-org/llama.cpp/tree/756aea708a097e27c1aa437c4f1a2059c592ab8a)를 받아 RTX 3060용 CUDA 아키텍처 86으로 빌드한다. 변환용 CPU PyTorch와 Transformers는 tools/converter에 분리한다. 학습 가상환경을 유지한 채 실행한다.

```bash
bash export_gguf.sh both
tools/llama.cpp/build/bin/llama-server --version
```

- `prepare`는 빌드·설치만 수행한다. 메모리가 부족하면 `JOBS=2 bash export_gguf.sh prepare`로 재시도한다.
- `merged`는 원래 가중치를 CPU에서 FP16으로 다시 읽고 LoRA를 병합한 뒤 outputs/merged-Q4_K_M.gguf로 양자화한다. Pi 배포에는 이 파일을 사용한다.
- `adapter`는 병합 없이 outputs/adapter.gguf를 만든다. 기준 GGUF와 함께 --lora로 로드한다. `both`는 둘 다 만든다.

## 5. 기준 모델과 비교 · 짧은 점검 약 1–5분, 전체 약 30–180분 예상

아래 [ggml-org 기준 파일](https://huggingface.co/ggml-org/Qwen3-1.7B-GGUF)은 Pi의 C1 기준과 SHA-256이 같다. 18181 포트가 비어 있어야 한다. 먼저 몇 문항을 시험한 뒤 전체 평가를 실행한다.

```bash
mkdir -p models
base=models/Qwen3-1.7B-Q4_K_M.gguf
curl -fL --retry 3 https://huggingface.co/ggml-org/Qwen3-1.7B-GGUF/resolve/daeb8e2d528a760970442092f6bf1e55c3b659eb/Qwen3-1.7B-Q4_K_M.gguf -o "$base"
echo "d2387ca2dbfee2ffabce7120d3770dadca0b293052bc2f0e138fdc940d9bc7b5  $base" | sha256sum -c - &&
  python eval.py --base "$base" --merged outputs/merged-Q4_K_M.gguf --limit 1 &&
  python eval.py --base "$base" --merged outputs/merged-Q4_K_M.gguf
python -m json.tool outputs/eval/summary.json | less
```

어댑터만 비교하려면 `--merged outputs/merged-Q4_K_M.gguf`를 `--adapter outputs/adapter.gguf`로 바꾼다. 전체 평가는 outputs/eval을 갱신한다. 이전 평가를 보존하려면 먼저 다른 곳에 복사한다. --limit은 outputs/eval-smoke만 쓴다.

평가는 CPU 전용으로 두 모델을 차례로 실행한다. 생성 4스레드, 배치 6스레드, 문맥 2048, 병렬 1, seed 42부터 시작하며 프롬프트 캐시와 non-thinking을 켜고 96토큰으로 제한한다. 독립적인 heldout과 C1 표준 17문항을 세 캐릭터에 대해 블록 꺼짐·관측 없음·합성 관측 있음으로 비교한다. 확장 26문항은 `--suite extended`를 붙인다. 앱의 고정 반응과 센서 라우팅은 거치지 않는다.

- summary.json에서 반복률, 근거 없는 수치·소리·화면 주장, 평균 길이, 기억 정답 포함 여부, 첫 토큰·전체 지연 p50/p95를 비교한다. 자동 판정은 인용과 부정문에서 틀릴 수 있다.
- 우사기는 문법 적용·미적용을 모두 측정한다. 서로 다른 외침 조합 수는 문장부호를 제외한다. 감정 기준은 채택한 heldout 답변의 런타임 감정이다. 기준 감정이 불명확하면 제외한다. 생성 감정이 불명확한 발성은 전체 일치율에서 미일치로 세고 ambiguous_emotions로 따로 센다. identifiable_emotion은 양쪽 감정을 판정할 수 있는 경우만 비교한다.
- blind.csv의 완결된 쌍을 사람이 비교하고 나서 key.json을 연다. partial이면 base.json과 lora.json에서 미완료 사유를 보고 paired 지표를 확인한다. failed면 로드·문법·오류를 해결한 뒤 재실행한다.

## 6. 결과 ZIP과 전달 · 약 1–5분

```bash
python bundle.py result
sha256sum -c persona-lora-result-*.sha256
```

미완료 문항을 검토해도 결과를 보존할 필요가 있으면 `python bundle.py result --allow-partial`을 쓴다. 시험 평가나 실패 결과는 묶을 수 없다. 결과에는 마지막 전체 평가의 해시와 일치하는 GGUF 한 개, 학습 로그, 평가 파일, 실제 설정, 원래 manifest.json, 내부 SHA256SUMS가 들어간다. 같은 날짜의 기존 결과는 별도 폴더에 보관한다. ZIP과 .sha256만 Drive로 돌려보내고 해시를 별도로 기록한다.

Pi의 설치 예시는 llama.cpp b12375다. 빌드가 다르므로 Pi 담당자는 서비스 변경 전에 대상 바이너리로 별도 포트에 로드하고 짧은 한국어 답변까지 확인한다. 실패하면 현재 서비스를 유지한다. 저장소의 software/docs/PERSONA_LORA_DEPLOY.md에 결과 검증, 포트 18080 전후 비교와 롤백 절차가 있다.

## WSL2 및 Windows

Windows에서는 WSL2 Ubuntu를 권장한다. Windows에 NVIDIA 드라이버를 설치하고 WSL2 안에서 nvidia-smi를 확인한 뒤 Linux 홈에서 Ubuntu 순서를 따른다. WSL 안에 Linux 디스플레이 드라이버를 따로 설치하지 않는다. [NVIDIA WSL 안내](https://docs.nvidia.com/cuda/wsl-user-guide/index.html)를 참고한다. Windows 네이티브 환경에서는 입력 ZIP 해시 확인과 보관이 가능하다. 위 Bash·CUDA 빌드와 패키지 조합의 실행 기준은 Ubuntu다.
