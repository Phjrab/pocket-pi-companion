# Raspberry Pi에서 페르소나 모델 교체와 복구

이 절차는 학습 PC에서 [결과 묶음](../../training/persona/README_TRAIN.md)을 만든 뒤 사용자가 실행한다. 여기서는 **병합한 `merged-Q4_K_M.gguf`만** 배포한다. `adapter.gguf`만 있으면 Ubuntu에서 병합본도 내보내고 다시 묶는다. 어댑터를 `-m`에 넣거나 병합본에 다시 적용하지 않는다.

[설치 스크립트](../scripts/install_pi_web_desktop.sh)의 사용자 서비스와 [C1 비교 조건](verification/persona-quality-20261125/C1-PERSONA-PROMPT-V2.md)을 기준으로 한다. Ubuntu에서 변환하는 llama.cpp는 C1의 b13132 (`756aea708a097e27c1aa437c4f1a2059c592ab8a`)이고 Pi 예시는 b12375다. 빌드가 달라서 실제 Pi 바이너리로 읽기와 답변 생성을 모두 시험한다.

## 1. Mac에서 결과 검증과 복사

터미널에서 `bash`를 시작한다. 날짜와 SSH 대상을 실제 값으로 바꾼다. 본인이 만든 zip과 .sha256을 같은 폴더에 내려받고, 학습 PC에 기록한 해시와 비교한다. 검증이 실패하면 전송하지 않는다.

```bash
set -euo pipefail
cd "$HOME/Downloads"
result=persona-lora-result-YYYYMMDD
target=pi@raspberrypi.local
shasum -a 256 -c "$result.sha256"
shasum -a 256 "$result.zip"
stage=$(mktemp -d)
unzip -q "$result.zip" -d "$stage"
cd "$stage"
shasum -a 256 -c SHA256SUMS
grep -E '  (\./)?merged-Q4_K_M\.gguf$' SHA256SUMS
test -s merged-Q4_K_M.gguf
shasum -a 256 merged-Q4_K_M.gguf > merged.sha256
cat merged.sha256
```

위 해시와 입력 커밋을 확인한 뒤 같은 셸에서 전송한다.

```bash
remote="$result"
ssh "$target" "mkdir -m 700 -- '$remote'"
scp merged-Q4_K_M.gguf merged.sha256 "$target:$remote/"
```

`mkdir`는 같은 이름이 이미 있으면 중단한다. 다시 전송할 때는 `remote="$result-retry"`처럼 새 디렉터리 이름을 고르고 다음 단계에도 같은 이름을 쓴다. `manifest.json`의 입력 커밋과 데이터 해시, `train_log.json` 및 `eval/`의 평가 결과는 Mac에서 확인한다.

## 2. Pi에서 현재 상태와 기준 성능 기록

Pi의 데스크톱 사용자로 로그인해 Bash에서 실행한다. 배포할 버전의 저장소 루트와 Python 환경이 필요하다. 아래 폴더와 날짜를 맞춘 뒤 **같은 셸**에서 2~4단계를 실행한다. 웹 앱에서 대화 중인 사람이 없을 때 시작한다. 각 평가에서 표준 17문항을 네 조건, 세 캐릭터, 두 시나리오로 총 408턴 실행하므로 상당한 시간이 필요하다.

```bash
set -euo pipefail
cd "$HOME/desk-mate"
source .venv/bin/activate
result=persona-lora-result-YYYYMMDD
candidate="$HOME/$result/merged-Q4_K_M.gguf"
(cd "$HOME/$result" && sha256sum -c merged.sha256)
unit=pocket-pi-demo-local-886e89a.service
ai="$HOME/pocket-pi-validation-20261114/local-ai"
bin="$ai/llama-b12375"
base="$ai/Qwen3-1.7B-Q4_K_M.gguf"
report=$(mktemp -d "$HOME/persona-check.XXXXXXXX")
echo "$report"
systemctl --user list-units --all 'pocket-pi-demo-local-*'
systemctl --user is-active "$unit"
systemctl --user cat "$unit" | tee "$report/before.service"
systemctl --user show "$unit" -p ExecStart -p DropInPaths
LD_LIBRARY_PATH="$bin" "$bin/llama-server" --version
printf '%s  %s\n' d2387ca2dbfee2ffabce7120d3770dadca0b293052bc2f0e138fdc940d9bc7b5 "$base" | sha256sum -c -
curl -fsS http://127.0.0.1:18080/health
git show b6d473b:software/pocket_pi/config/personas.json > "$report/baseline.json"
measure_persona() {
  PYTHONPATH="$PWD/software" python software/scripts/evaluate_persona_v2.py \
    --suite standard --cache-prompt --seed 42 --scenario none --scenario observed \
    --baseline-personas "$report/baseline.json" \
    --endpoint http://127.0.0.1:18080/v1/chat/completions \
    --model-label "Pi CPU b12375 t3/tb3 c2048 np1 $1" > "$report/$1.json"
}
measure_persona before
```

기존 서비스가 다른 빌드나 모델을 쓰거나 `DropInPaths`에 기존 재정의가 있으면 여기서 멈추고 실제 설정과 롤백 경로를 먼저 확인한다. 얕은 복제라 `b6d473b`가 없으면 Mac의 전체 저장소에서 같은 `git show` 결과를 복사한다. 비교 두 번에 동일한 기준 파일을 쓴다.

## 3. Pi 빌드에서 별도 로드 시험

운영 서버를 유지한 채 18181 포트와 두 번째 모델을 위한 메모리가 있는지 확인한다. 포트가 사용 중이거나 메모리가 부족하면 시험을 미룬다. 로그에 텐서·GGUF·채팅 템플릿 오류가 있거나 답변을 얻지 못하면 교체하지 않는다.

```bash
free -h
ss -ltn 'sport = :18181'
test -z "$(ss -H -ltn 'sport = :18181')"
(
  LD_LIBRARY_PATH="$bin" HF_HUB_OFFLINE=1 "$bin/llama-server" -m "$candidate" \
    --host 127.0.0.1 --port 18181 --alias local -ngl 0 -t 3 -tb 3 -c 2048 -np 1 \
    --jinja --chat-template-kwargs '{"enable_thinking":false}' --no-webui \
    > "$report/load.log" 2>&1 &
  pid=$!
  trap 'kill "$pid" 2>/dev/null || true' EXIT
  curl -fsS --retry 45 --retry-delay 1 --retry-connrefused --max-time 3 http://127.0.0.1:18181/health
  kill -0 "$pid"
  curl -fsS --max-time 90 http://127.0.0.1:18181/v1/chat/completions \
    -H 'Content-Type: application/json' \
    -d '{"model":"local","messages":[{"role":"user","content":"반가워! 짧게 인사해 줘."}],"max_tokens":96,"seed":42}' \
    | python -c 'import json,sys; text=json.load(sys.stdin)["choices"][0]["message"]["content"].strip(); print(text); sys.exit(int(not text))'
)
```

## 4. 모델 경로만 재정의하고 같은 평가 재실행

기존 실행 명령에서 모델 파일 경로만 바꿔 전용 사용자 drop-in에 기록한다. 기존 서비스 파일, 기본 GGUF, 웹과 키오스크 설정은 그대로 둔다. 재시작 후 오류가 나면 아래 5단계로 바로 복구한다.

```bash
test -z "$(systemctl --user show "$unit" -p DropInPaths --value)"
fragment=$(systemctl --user show "$unit" -p FragmentPath --value)
override="$HOME/.config/systemd/user/$unit.d/90-persona-lora.conf"
python - "$fragment" "$override" "$result" <<'PY'
from pathlib import Path
import re
import sys
source, target, name = sys.argv[1:]
if not re.fullmatch(r'persona-lora-result-[0-9]{8}[-a-zA-Z0-9_]*', name):
    raise SystemExit("결과 폴더 이름을 확인하세요.")
commands = [s for s in Path(source).read_text().splitlines() if s.startswith('ExecStart=')]
old = ' -m %h/pocket-pi-validation-20261114/local-ai/Qwen3-1.7B-Q4_K_M.gguf '
if len(commands) != 1 or commands[0].count(old) != 1 or commands[0].endswith(chr(92)):
    raise SystemExit("설치 스크립트와 실행 경로가 다릅니다. 중단합니다.")
new = commands[0].replace(old, f' -m %h/{name}/merged-Q4_K_M.gguf ')
Path(target).parent.mkdir(parents=True, exist_ok=True)
with open(target, 'x') as f:
    f.write('[Service]\nExecStart=\n' + new + '\n')
PY
systemctl --user daemon-reload
systemctl --user restart "$unit"
curl -fsS --retry 45 --retry-delay 1 --retry-connrefused --max-time 3 http://127.0.0.1:18080/health
pid=$(systemctl --user show "$unit" -p MainPID --value)
tr '\0' '\n' < "/proc/$pid/cmdline" | grep -Fx "$candidate"
measure_persona after
python - "$report" <<'PY'
from pathlib import Path
import json, sys
for label in ('before', 'after'):
    report = json.loads((Path(sys.argv[1]) / f'{label}.json').read_text())
    for cell, metrics in report['summary'].items():
        print(label, cell, metrics)
    for row in report['results']:
        if row['version'] == 'v2' and row['attempts'] and not row['sensor_block']:
            print(row['character'], row['question'], row.get('reply', row.get('error')))
PY
```

`v2/off`와 `v2/on`을 각각 전후로 대조한다. `first_token`과 `total_model`의 p50·p95는 밀리초다. 완료 수와 오류, 모델 반복률, 미제공 관측 주장, 우사기 외침과 두 캐릭터의 말투도 확인한다. 장치에서 인사·걱정·기억 질문을 직접 해 보고 체감 지연이나 응답 품질이 나빠지면 복구한다. 유지하는 동안 결과 폴더의 GGUF를 이동하지 않는다.

## 5. 롤백

새 Bash에서도 실행할 수 있다. 앞서 만든 재정의 한 개만 사용자 홈의 새 백업 폴더로 옮긴 뒤 기본 모델 경로와 응답 상태를 검증한다.

```bash
set -euo pipefail
unit=pocket-pi-demo-local-886e89a.service
override="$HOME/.config/systemd/user/$unit.d/90-persona-lora.conf"
base="$HOME/pocket-pi-validation-20261114/local-ai/Qwen3-1.7B-Q4_K_M.gguf"
test -s "$base"
test -f "$override"
mv "$override" "$(mktemp -d "$HOME/persona-rollback.XXXXXXXX")/"
systemctl --user daemon-reload
systemctl --user restart "$unit"
curl -fsS --retry 45 --retry-delay 1 --retry-connrefused --max-time 3 http://127.0.0.1:18080/health
pid=$(systemctl --user show "$unit" -p MainPID --value)
tr '\0' '\n' < "/proc/$pid/cmdline" | grep -Fx "$base"
systemctl --user is-active "$unit"
```

재시작이 실패하면 `journalctl --user -u "$unit" -n 80 --no-pager`에서 메모리 부족과 파일 경로, 모델 로드 오류를 확인한다.
