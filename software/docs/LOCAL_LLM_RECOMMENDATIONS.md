# Raspberry Pi 5 로컬 LLM 추천 및 검증 계획

개정일: 2026-11-14 (기존 조사: 2026-10-22). 대상: Raspberry Pi 5 8GB, CPU 추론, 320×240 애니메이션 UI, 한국어 캐릭터 대화와 향후 로컬 ASR/TTS. 공식 Active Cooler 사용을 계획 조건으로 두되 장착·냉각 성능은 별도 확인한다.

이번 개정은 A1이 전달한 실기기 RAM 7.9 GiB / 가용 7.4 GiB, Debian 13 aarch64 환경을 반영한다. 사용자 장치는 터치 HDMI이며 마이크·스피커가 없어 실제 음성 왕복 검증은 보류한다. Qwen 원제작 [1.7B 카드](https://huggingface.co/Qwen/Qwen3-1.7B)·[0.6B 카드](https://huggingface.co/Qwen/Qwen3-0.6B)의 Apache-2.0 표기와 아래 두 배포 파일의 크기를 2026-11-14 재확인했다. 다른 비교 후보의 정보는 기존 조사 범위이며 이번에 재선정하지 않았다.

**이 문서는 후보 제안과 제한된 텍스트 실측 기록이다.** 2026-11-14 A0가 공식 ARM64 서버와 1.7B GGUF를 내려받아 해시를 확인하고 Pi에서 고정 한국어 프롬프트를 두 번 실행했다. API/어댑터 경로는 성공했지만 한국어 품질·지연 분포·음성 왕복 합격을 의미하지 않는다. 서비스는 등록하지 않았고 UI의 `voice.enabled=false`를 유지했다. 다른 후보는 실행하지 않았다. 최신 모델 전체의 순위표가 아니라 이 프로젝트의 짧은 음성 대화를 위한 보수적인 시작점이다.

## 1. 우선 선택

- **주력: Qwen3-1.7B, GGUF Q4_K_M, non-thinking.** 작은 모델 중 한국어와 캐릭터 말투를 함께 시험할 첫 기준점. 4B보다 메모리·연산 여유를 남기는 선택이며, Pi에서 더 좋은 체감 품질을 보장한다는 뜻은 아니다.
- **저지연 우선 대체: Qwen3-0.6B, GGUF Q4_K_M, non-thinking.** 짧은 인사·반응 중심. 연산량 감소에 따른 지연 개선을 기대하지만 실측 전에는 ‘몇 배 빠름’이라고 말하지 않는다. 복잡한 지시·한국어 자연스러움·캐릭터 일관성이 떨어질 수 있다.
- **설정 단순화 대안: Qwen2.5-1.5B-Instruct Q4_K_M.** thinking 제어 없이 대화 연결을 먼저 확인하기 좋다. 주력보다 실제로 빠른지는 따로 측정한다.
- **품질 비교용: Qwen3-4B-Instruct-2507 Q4_K_M.** 음성 왕복 지연을 감수할 수 있을 때만 비교. ‘8GB에 가중치가 들어간다’와 ‘UI·ASR·TTS와 쾌적하게 동작한다’는 다르다.

Qwen3 공식 자료는 한국어를 지원 언어에 포함하고 역할극·지시 따르기를 강조하지만, 이는 이 Pi와 이 캐릭터의 한국어 평가 결과가 아니다. 프롬프트를 짧게 유지하고 실제 사용자가 듣는 문장으로 평가한다. [공식 Qwen3 소개](https://qwenlm.github.io/blog/qwen3/)

## 2. 후보와 배포본 구분

파일 크기는 아래 배포 페이지에 표시된 대략적인 **십진 GB/MB**이며 전체 RAM 사용량이 아니다. GGUF 제작자·리비전·양자화 방식에 따라 달라진다. `Q4_K_M`은 혼합 정밀도를 사용하는 양자화 이름이므로 단순히 파라미터 수 × 0.5바이트로 파일 크기를 확정하지 않는다.

| 모델 / 역할 | 확인한 GGUF 파일 | 표시 크기 | 라이선스 / 판단 |
|---|---|---:|---|
| Qwen3-1.7B / 주력 | ggml-org의 `Qwen3-1.7B-Q4_K_M.gguf` | 1.28 GB | Apache-2.0. llama.cpp 개발 조직 배포본이며 Qwen 자체 배포와 구분 |
| Qwen3-0.6B / 저지연 대체 | Unsloth의 `Qwen3-0.6B-Q4_K_M.gguf` | 397 MB | Apache-2.0. 제3자 양자화본 |
| Qwen2.5-1.5B-Instruct / 단순화 대안 | Qwen의 `qwen2.5-1.5b-instruct-q4_k_m.gguf` | 1.12 GB | Apache-2.0. 모델 제작자 배포본 |
| Qwen3-4B-Instruct-2507 / 품질 비교 | Unsloth의 `Qwen3-4B-Instruct-2507-Q4_K_M.gguf` | 2.50 GB | Apache-2.0. 제3자 양자화본 |
| Qwen3.5-2B / 최신 계열 비교 후보 | Unsloth의 `Qwen3.5-2B-Q4_K_M.gguf` | 1.28 GB | Apache-2.0. 주력과 별도로 호환성·품질·지연 검증 |

파일 확인 출처: [ggml-org 1.7B](https://huggingface.co/ggml-org/Qwen3-1.7B-GGUF/tree/main), [Unsloth 0.6B](https://huggingface.co/unsloth/Qwen3-0.6B-GGUF/tree/main), [Qwen 1.5B](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/tree/main), [Unsloth 4B](https://huggingface.co/unsloth/Qwen3-4B-Instruct-2507-GGUF/tree/main), [Unsloth 3.5-2B](https://huggingface.co/unsloth/Qwen3.5-2B-GGUF/tree/main).

2026-11-14 재확인: ggml-org의 `Qwen3-1.7B-Q4_K_M.gguf`는 **1.28 GB**, Unsloth의 `Qwen3-0.6B-Q4_K_M.gguf`는 **397 MB**로 표시되며 두 배포 저장소도 Apache-2.0을 표기한다. 원제작자 Qwen 모델 카드와 양자화 배포자는 구분한다. 확인된 8GB RAM에서 UI·향후 ASR/TTS 여유를 남기기 위해 기존 주력 1.7B / 대체 0.6B 순서를 유지한다. 1.7B의 제한된 두 요청 실측은 아래에 기록했으며, 0.6B 비교·한국어 품질 점수·지연 분포는 미측정이다.

주의: 확인 시점의 [Qwen 공식 1.7B GGUF](https://huggingface.co/Qwen/Qwen3-1.7B-GGUF/tree/main)와 [공식 0.6B GGUF](https://huggingface.co/Qwen/Qwen3-0.6B-GGUF/tree/main)는 Q8_0 파일을 제공한다. 위의 Q4_K_M을 이 저장소에서 받을 수 있다고 가정하지 않는다. 전체 저장소 크기나 자동 선택된 기본 양자화를 원하는 단일 파일 크기와 혼동하지 않는다.

### 모델별 유의점

- Qwen3-1.7B: 공식 컨텍스트 32,768. 기본 thinking을 끄고 사용한다. 공식 non-thinking 샘플링은 temperature 0.7, top_p 0.8, top_k 20, min_p 0이다. `/no_think`는 소프트 지시이고 템플릿의 `enable_thinking=false`가 더 명시적이다. [공식 모델 카드](https://huggingface.co/Qwen/Qwen3-1.7B)
- Qwen3-0.6B: 공식 컨텍스트 32,768, 같은 thinking/non-thinking 계열. 작은 크기를 이유로 사실 확인·긴 상담·복잡한 명령 수행을 맡기지 않는다. [공식 모델 카드](https://huggingface.co/Qwen/Qwen3-0.6B)
- Qwen2.5-1.5B-Instruct: 한국어를 포함한 다국어와 역할 설정 지원, 컨텍스트 32,768. **Base가 아닌 Instruct**를 선택한다. [공식 모델 카드](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct)
- Qwen3-4B-Instruct-2507: 컨텍스트 262,144, **non-thinking 전용**이라 `enable_thinking=false`가 필요 없다. 이름이 비슷한 Qwen3-4B 또는 Thinking-2507과 바꾸어 쓰지 않는다. 이 프로젝트에서 256K 컨텍스트를 할당하지 않는다. [공식 모델 카드](https://huggingface.co/Qwen/Qwen3-4B-Instruct-2507)
- Qwen3.5-2B: 2026년 계열을 누락하지 않기 위한 비교 후보. 공식 카드상 non-thinking이 기본이며, 201개 언어·방언과 262,144 컨텍스트를 안내한다. thinking 반복 루프 경고도 있다. 텍스트 대화만 사용할 때 비전 모델·mmproj를 불필요하게 추가하지 않는다. 최신 아키텍처의 ARM CPU 동작과 실제 한국어 응답을 확인하기 전 주력 교체를 확정하지 않는다. Qwen3의 소프트 thinking 지시를 그대로 적용하지 않는다. [공식 모델 카드](https://huggingface.co/Qwen/Qwen3.5-2B)

추가 후보의 함정:

- Qwen2.5-3B-Instruct는 한국어 후보지만 **Qwen Research 라이선스**이며 1.5B의 Apache-2.0과 같지 않다. 상업 배포 등 목적이 바뀌면 해당 조건부터 확인한다. [공식 카드/라이선스 링크](https://huggingface.co/Qwen/Qwen2.5-3B-Instruct)
- Gemma 3 1B의 작은 크기만 보고 한국어 주력으로 확정하지 않는다. 가족 전체의 다국어 홍보를 개별 1B 한국어 품질 보증으로 읽지 않는다. 1B 컨텍스트는 32K이며 Gemma 이용 조건이 적용된다. [공식 카드](https://ai.google.dev/gemma/docs/core/model_card_3)
- 최신 Gemma 4 E2B/E4B도 별도 후보이나 ‘E’는 유효 파라미터 수다. 공식 표의 임베딩 포함 수치는 각각 5.1B/8B이므로 일반 2B/4B 모델과 RAM을 같게 계산하지 않는다. Gemma 4는 Apache-2.0이며 이전 Gemma 조건과도 구분한다. 현재 텍스트 전용 어댑터에 네이티브 오디오 기능이 자동 연결되는 것은 아니다. [공식 카드](https://ai.google.dev/gemma/docs/core/model_card_4)

## 3. 8GB 메모리 예산

아래는 **실측이 아닌 설계상 예약 예산**이다. 실제 점유량은 서버 로그, RSS/PSS, 시스템 `MemAvailable`로 확인한다.

- OS·UI·오디오 버퍼: 1.5–2 GiB 정도를 먼저 예약해 계획한다.
- ASR·TTS 작업 여유: 1.5–2 GiB를 임시 예약한다. 아직 모델을 정하지 않았으므로 충분하다는 보장이 없고, 큰 음성 모델에는 더 필요할 수 있다.
- 여유 메모리 목표: 작업 중 `MemAvailable` 1 GiB 이상. 이는 프로젝트의 초기 합격 기준이지 제조사 보장이 아니다.
- 나머지를 LLM 가중치, KV 캐시, 계산 버퍼, 런타임에 배분한다. 1.28 GB 파일은 약 1.19 GiB이고 **LLM 전체가 1.19 GiB라는 뜻은 아니다**.

처음에는 컨텍스트 2,048, 동시 요청 1개로 시작한다. 실제 필요가 확인되면 4,096과 비교한다. 모델 카드의 32K/256K는 가능한 상한 설명이지 Pi 권장 설정이 아니다. 컨텍스트는 시스템 지시·사용자 입력·대화 이력·출력을 모두 포함한다. 현 앱은 캐릭터별 RAM 기억에서 최대 4개 완결 턴 / 8,192 UTF-8 바이트의 이력을 전송한다. 바이트 제한은 토큰 제한이 아니므로 긴 입력·이력이 2,048 컨텍스트를 넘지 않는지 서버 토크나이저 기준으로 확인한다. 재생 성공·세대/캐릭터 일치 때만 기억하며 취소·실패·데모는 저장하지 않는다. [기억 계약](CONVERSATION_MEMORY.md)

ASR → LLM → TTS 순차 실행을 유지하고 주력·대체 모델 서버를 동시에 상주시켜 메모리를 낭비하지 않는다. 교체는 이전 서버 종료 후 명시적으로 수행한다. 캐릭터 스킨마다 같은 LLM을 중복 로드하지 않는다. swap 사용 증가·OOM·UI 프레임 끊김이 발생하면 출력/컨텍스트/음성 모델부터 줄인다. 더 큰 swap을 성능 해결책으로 간주하지 않는다.

## 4. llama.cpp 실행 예시

**사용자가 별도로 준비한 신뢰할 수 있는 ARM64 llama.cpp와 로컬 GGUF가 있다는 전제의 예시이며 실행하지 않았다.** 최신 문서와 설치 버전의 플래그가 다를 수 있으므로 먼저 `llama-server --version`과 `llama-server --help`를 기록한다. 확인 후 빌드 커밋·모델 리비전·SHA-256을 고정한다. Pi의 CPU-only 시작점이며 GPU 오프로딩이나 원격 RPC는 사용하지 않는다.

```sh
llama-server \
  -m /absolute/path/Qwen3-1.7B-Q4_K_M.gguf \
  --alias local --host 127.0.0.1 --port 8080 \
  -ngl 0 -t 3 -tb 3 -c 2048 -np 1 -b 128 -ub 128 \
  --jinja --chat-template-kwargs '{"enable_thinking":false}' \
  --temp 0.7 --top-p 0.8 --top-k 20 --min-p 0
```

3개 스레드는 UI·음성과의 경합을 줄이기 위한 **시험 시작값**이지 CPU 코어를 독점 예약하는 설정이 아니다. 4개와 비교한다. 0.6B 대체는 파일만 해당 Q4_K_M으로 바꿔 같은 제어를 시험한다. Qwen2.5 Instruct 또는 4B-Instruct-2507은 thinking kwargs를 제거하고 해당 모델의 권장 샘플링부터 검토한다. 모델에 포함된 채팅 템플릿을 우선 사용한다. `--reasoning-format none`은 생각 생성을 끄는 옵션이 아니므로 대용으로 쓰지 않는다. [서버 옵션 공식 문서](https://github.com/ggml-org/llama.cpp/blob/master/tools/server/README.md)

`-hf`, 자동 다운로드, 모델 라우터, 클라우드 fallback을 런타임에 추가하지 않는다. 다운로드는 설치 준비 단계로 분리하고, 실제 대화 시에는 모든 가중치·토크나이저·음성 자원이 로컬에 있어야 한다. loopback 바인딩만으로 서버의 외부 통신 부재까지 증명되지는 않는다. 최종 검증에서는 외부 네트워크를 끊고 정상 대화를 확인한다.

## 5. 현재 코드와 연결할 때

확인한 파일: `pocket_pi/voice.py`, `pocket_pi/app.py`, `config/example.json`, `config/personas.json`, [VOICE_BACKENDS.md](VOICE_BACKENDS.md).

- `LocalLLM`은 `http://127.0.0.1:8080/v1/chat/completions`에 비스트리밍 요청을 보내고 `choices[0].message.content`를 읽는다. 위 서버의 `--alias local`은 앱 기본 모델 이름과 맞는다.
- 숫자 loopback만 허용한다. `localhost`나 LAN 주소로 바꾸지 않는다. OpenAI 형태의 JSON을 쓸 뿐 OpenAI API·키를 사용하는 구조가 아니다.
- 앱이 읽는 LLM 설정은 `voice.llm_endpoint`, `voice.llm_model`이다. 기존 voice 항목을 보존하고 이 키만 맞춘다. ASR/TTS가 없는 상태에서 `voice.enabled=true`만 설정한다고 음성 대화가 완성되지는 않는다.
- **현재 앱 기본 LLM 제한은 요청 경과시간 기준 20초 wall-clock budget, 160 출력 토큰이다.** 헤더·본문 대기를 포함하며, watcher가 약 20ms 간격으로 취소/기한을 확인해 socket shutdown으로 읽기를 중단한다. 연결 수립은 남은 기한 또는 최대 250ms로 제한된다. OS 스케줄링을 포함한 hard real-time 보장은 아니다. `app.py`는 생성 시 timeout/max_tokens를 넘기지 않는다. config에 `llm_timeout`, `llm_max_tokens` 같은 임의 키를 더해도 현재는 반영되지 않는다.
- 짧은 말풍선·음성에는 64–96 출력 토큰을 시험하고 필요 시 128로 늘리는 것을 권한다. 토큰 수는 한국어 글자 수가 아니며 문장이 중간에 잘리지 않는지도 검사한다. 서버 기본 생성 길이만 설정해 앱 요청의 명시적 `max_tokens=160`이 반드시 제한된다고 가정하지 않는다.
- 어댑터 자체를 별도 통합 코드에서 사용할 경우 다음처럼 지정할 수 있다. **아래 코드는 현 UI 앱 설정을 바꿔 주지 않으며 실행하지 않았다.** 60초는 초기 시험용 여유이지 사용자 응답 목표가 아니다.

```python
from pocket_pi.voice import LocalLLM

llm = LocalLLM(
    endpoint="http://127.0.0.1:8080/v1/chat/completions",
    model="local",
    timeout=60,
    max_tokens=96,
    system_prompt="한국어로 친근하게 한두 문장만 답하세요. 모르면 모른다고 말하세요.",
)
```

현재 앱은 답 전체가 끝나야 TTS를 시작한다. 서버의 첫 토큰이 빨라도 실제 첫 음성은 늦을 수 있다. HTTP 경과시간 기한·취소 watcher와 제한된 캐릭터별 history 관리는 구현돼 있으며 mock/loopback 회귀 검증과 실제 Pi 모델 성능은 구분한다. 클라이언트 연결을 닫아도 독립 모델 서버의 생성·메모리 해제가 즉시 멈춘다는 보장은 없다. 스트리밍·문장별 TTS는 별도 구현 항목이다. [음성 계약과 검증](VOICE_BACKENDS.md)

## 6. 캐릭터 말투와 화면

모델을 캐릭터별로 바꾸기보다 기존 `personas.json`의 시스템 프롬프트를 사용한다. 다음은 새 대화 모델 평가에 쓸 예시이며 캐릭터 공식 설정이 아니다.

> 너는 작은 기기 속 친근한 대화 친구다. 한국어 반말로 따뜻하게 한두 문장만 답한다. 답은 보통 60자 안팎으로 짧게 한다. 모르는 일은 지어내지 않는다. 전달받지 않은 센서 관측이나 과거 대화를 안다고 하지 않는다. 시스템 설명, 생각 과정, 마크다운, 감정 태그는 말하지 않는다.

스킨별 말투·유머·반응 차이를 소수의 예문으로 시험한다. 화면은 현재 애니메이션/상태 로직이 맡고 LLM 출력으로 임의 하드웨어 동작을 실행하지 않는다. 구조화된 감정 출력을 도입하려면 허용값 검증과 실패 시 기본 상태를 별도로 구현해야 한다. 현재 `content` 전체를 TTS에 넘기는 경로에 JSON·생각 태그를 넣지 않는다. ‘길이 제한’ 지시는 보장 기능이 아니므로 실제 출력으로 확인한다.

## 7. Pi 실측 계획과 합격 기준

### 기록할 환경

Pi 5 8GB, OS/커널 64비트 버전, 실제 CPU 클록, 공식 Active Cooler 동작, 전원·저장장치, ambient 온도, llama.cpp 커밋/빌드 옵션, GGUF 리비전·SHA-256, 양자화 종류, 컨텍스트, 스레드, 프롬프트 토큰 수를 남긴다. 이번에 확인한 환경·서버/모델 설정은 아래에 기록했다. 냉각·온도·클록과 통계 벤치는 별도 확인이 필요하다.

### 2026-11-14 Pi 텍스트 요청 2회

A0가 Debian 13 aarch64 Pi 8GB에서 기존 UI를 동시에 실행하며 측정했다. 원본 [result.json](verification/pi-20261114/llm-text-1/result.json)과 [server.log](verification/pi-20261114/llm-text-1/server.log)를 보존한다.

- 서버: 공식 [b12375 ARM64 CPU 배포](https://github.com/ggml-org/llama.cpp/releases/tag/b12375), 18,963,094 bytes, MIT. archive SHA-256 `122ae6ea1a24d713ca9a3e9094fcc1c766e6547373a7356f97668f24310daf13` 일치, `ldd` 정상, `--version`은 `1.0.0-dev`, build 12375, commit `9d25e0014` 확인.
- 모델: ggml-org의 [고정 1.7B Q4_K_M 파일](https://huggingface.co/ggml-org/Qwen3-1.7B-GGUF/resolve/daeb8e2d528a760970442092f6bf1e55c3b659eb/Qwen3-1.7B-Q4_K_M.gguf), revision `daeb8e2d528a760970442092f6bf1e55c3b659eb`, 1,282,439,264 bytes. SHA-256 `d2387ca2dbfee2ffabce7120d3770dadca0b293052bc2f0e138fdc940d9bc7b5` 일치. [Qwen 원제작 카드](https://huggingface.co/Qwen/Qwen3-1.7B)와 배포 저장소는 Apache-2.0 표기.
- 설정: `127.0.0.1:18080`, CPU `-t 3 -tb 3`, ctx 2048, slot 1, `-ngl 0`, `enable_thinking=false`, alias local. 실제 `LocalLLM` 어댑터, 요청 기한 20초, 출력 상한 96토큰, history 없음.
- readiness **4.629761초**; 비스트리밍 완료 initial **4.705039초**, warm **4.688073초**. 같은 프롬프트를 반복한 2개 표본이므로 p50/p95·TTFT·tok/s나 일반 성능으로 해석하지 않는다. warm은 프롬프트 캐시 영향을 받을 수 있다.
- 서버 프로세스 peak RSS **2,398,160 KiB**, 종료 직전 RSS **2,376,512 KiB**. UI·OS·향후 ASR/TTS를 합친 전체 RAM 사용량이 아니다. TERM 종료 코드 0, 서비스 등록 없음.

첫 응답은 “안녕! 오늘은 작은 아이디어를 나누는 것처럼 보여야 할까요?”로 요청에 비해 어색했다. 두 번째는 함께 읽는 책·먹는 음식을 제안했다. 두 요청의 API/어댑터 성공과 한국어 품질 합격은 별도다. 마이크·스피커가 없어 녹음·ASR·한국어 TTS·재생·전체 음성 왕복은 여전히 미검증이다.

### 처리량과 사용자 지연을 분리

공식 `llama-bench`는 pp(프롬프트 처리)와 tg(토큰 생성)를 구분한다. 다음은 실행 예정 예시다. 합성 벤치는 한국어 품질이나 실제 음성 왕복 시간을 대신하지 않는다. [벤치 도구 문서](https://github.com/ggml-org/llama.cpp/blob/master/tools/llama-bench/README.md)

```sh
llama-bench -m /absolute/path/Qwen3-1.7B-Q4_K_M.gguf \
  -ngl 0 -t 3,4 -p 128,512 -n 64,128 -b 128 -ub 128 -r 5 -o json
```

1. 주력·대체·1.5B·4B·3.5-2B를 동일 조건에서 각각 시험한다. 모델은 한 번에 하나만 로드한다. cold load와 warm 응답을 분리한다.
2. 실제 한국어 질문 최소 20개를 각 3회 실행한다. 인사, 위로, 농담, 사용자 정정, 존댓말/반말, 모르는 사실, 센서 정보 없음, 긴 입력, 캐릭터 변경을 포함한다. 같은 문장을 반복해 p50/p95 지연을 기록한다.
3. 진단용 스트리밍 요청으로 TTFT를 따로 재고, 현 앱의 비스트리밍 완료 시간도 별도로 잰다. ASR 시간·LLM 완료·TTS 합성·첫 음성까지의 총 시간을 분해한다. 현재 5초 고정 녹음 시간을 포함한 값과 녹음 종료 이후 값을 구분한다.
4. UI 애니메이션과 오디오를 켜고 10분 이상 연속 실행한다. 온도·클록·throttling·RSS/PSS·MemAvailable·swap·터치 지연·오디오 끊김을 확인한다. 공랭 장착만으로 throttling이 없다고 단정하지 않는다.
5. 외부 네트워크 단절 상태에서 앱 시작·모델 로드·여러 대화·취소·캐릭터 변경을 확인한다. 누락 모델 때문에 자동 다운로드하거나 외부 API를 시도하지 않아야 한다.

초기 목표(측정 결과가 아님): LLM warm 완료 p95 15초 이내, 녹음 종료 후 첫 음성 p95 20초 이내, 메모리 여유 1 GiB 이상, OOM·지속 swap·출력 생각 태그 0회, 한국어/캐릭터 지시 준수 90% 이상. 짧은 문장과 64–96토큰부터 시험한다. 이 기준을 못 맞추면 0.6B나 사전 정의된 짧은 반응으로 낮추고, 품질 저하가 크면 사용자가 지연과 품질 중 무엇을 우선할지 결정한다. 현재 앱의 20초 timeout과도 충돌하지 않는지 확인한다.

### 결과를 채울 때

| 모델/리비전 | t / ctx / 출력 제한 | pp / tg tok/s | TTFT p50/p95 | LLM 완료 p95 | 첫 음성 p95 | peak RAM / 최소 MemAvailable | 한국어 점수 / 문제 |
|---|---|---|---|---|---|---|---|
| Qwen3-1.7B / daeb8e2 (2요청) | t3, tb3 / 2048 / 96 | 미측정 | 미측정 | 미측정 (개별 4.705039초 / 4.688073초) | 미측정 | 서버 peak RSS 2,398,160 KiB / 최소 가용량 미측정 | 점수 미측정, 첫 응답 어색함 |

최종 선택은 **한국어 품질 + 첫 음성 지연 + UI 안정성**으로 내린다. PC/GPU 벤치, 다른 Pi 보드, 다른 양자화의 tok/s를 이 기기의 측정치로 옮겨 쓰지 않는다.

## 8. 배포 전 체크

- 모델 원본 카드와 양자화 배포자를 구분하고 다운로드한 파일명·리비전·해시를 기록한다.
- Apache-2.0 표기만으로 캐릭터 이미지·실존 인물 음성·제3자 자료 권리가 생기지 않는다. 각 자원의 사용 조건을 별도로 유지한다.
- 가중치는 코드 저장소에 무심코 커밋하지 않는다. 프로젝트와 자산의 private 상태를 유지한다.
- 설치와 라이선스 확인이 끝난 다음에만 실제 음성 모드를 활성화한다. 모델/TTS를 앱이 자동 수급하지 않게 한다.
- 본 문서의 설정은 제안이며, 현재 앱 기능·테스트 통과·실물 성능 인증으로 해석하지 않는다.
