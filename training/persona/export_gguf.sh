#!/usr/bin/env bash
# Run inside the training venv. Keep converter dependencies out of Unsloth's environment.
set -euo pipefail
cd "$(dirname "$0")"
mode=${1:-both}
case "$mode" in
  prepare|adapter|merged|both) ;;
  *) echo "usage: bash export_gguf.sh [prepare|adapter|merged|both]" >&2; exit 2 ;;
esac
commit=756aea708a097e27c1aa437c4f1a2059c592ab8a
repo=tools/llama.cpp
bin=$repo/build/bin
convert=tools/converter/bin/python
mkdir -p tools outputs
if [[ ! -d "$repo/.git" ]]; then
  [[ ! -e "$repo" ]] || { echo "기존 $repo 경로를 확인하세요." >&2; exit 1; }
  git init -q "$repo"
  git -C "$repo" remote add origin https://github.com/ggml-org/llama.cpp.git
fi
if ! git -C "$repo" rev-parse --verify HEAD >/dev/null 2>&1; then
  git -C "$repo" fetch --depth=1 origin "$commit"
  git -C "$repo" checkout --detach "$commit"
fi
if [[ "$(git -C "$repo" rev-parse HEAD)" != "$commit" ]] || ! git -C "$repo" diff --quiet HEAD; then
  echo "llama.cpp 커밋 또는 소스가 다릅니다. 별도 폴더에서 실행하세요." >&2
  exit 1
fi
if [[ ! -x "$bin/llama-server" || ! -x "$bin/llama-quantize" ]]; then
  cmake -S "$repo" -B "$repo/build" -DGGML_CUDA=ON -DCMAKE_CUDA_ARCHITECTURES=86 \
    -DCMAKE_BUILD_TYPE=Release -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_SERVER=ON
  cmake --build "$repo/build" --config Release --target llama-server llama-quantize -j "${JOBS:-4}"
fi
if [[ ! -f "tools/converter/$commit.ready" ]]; then
  python -m venv tools/converter
  "$convert" -m pip install --index-url https://download.pytorch.org/whl/cpu torch==2.11.0
  "$convert" -m pip install transformers==4.57.6 numpy==2.2.6 protobuf==4.25.8 \
    sentencepiece==0.2.1 PyYAML==6.0.3 safetensors==0.6.2
  # Use the converter's own gguf-py via the default import in both scripts.
  "$convert" "$repo/convert_lora_to_gguf.py" --help >/dev/null
  "$convert" "$repo/convert_hf_to_gguf.py" --help >/dev/null
  touch "tools/converter/$commit.ready"
fi
[[ "$mode" != prepare ]] || exit 0
test -s outputs/adapter/adapter_model.safetensors
tmp=$(mktemp -d "$PWD/tools/export.XXXXXXXX")
trap 'rm -rf -- "$tmp"' EXIT
python - "$tmp" "$mode" <<'PY'
from pathlib import Path
import json
import sys

from huggingface_hub import snapshot_download
from train_lora import load_config

tmp = Path(sys.argv[1])
cfg = load_config(Path('config.yaml'))
adapter = Path('outputs/adapter')
meta = json.loads((adapter / 'adapter_config.json').read_text())
if (meta['base_model_name_or_path'], meta.get('revision')) != (cfg['model_name'], cfg['revision']):
    raise SystemExit('학습한 베이스와 config.yaml 설정이 다릅니다.')
base = snapshot_download(cfg['model_name'], revision=cfg['revision'], token=False,
                         allow_patterns=['*.json', '*.safetensors', '*.txt', '*.jinja'])
(tmp / 'base').symlink_to(base, target_is_directory=True)
if sys.argv[2] != 'adapter':
    import torch
    from peft import PeftModel
    from transformers import AutoModelForCausalLM, AutoTokenizer

    model = AutoModelForCausalLM.from_pretrained(base, dtype=torch.float16, local_files_only=True)
    merged = PeftModel.from_pretrained(model, adapter).merge_and_unload(safe_merge=True)
    merged.save_pretrained(tmp / 'merged', safe_serialization=True)
    AutoTokenizer.from_pretrained(base).save_pretrained(tmp / 'merged')
PY
if [[ "$mode" != merged ]]; then
  "$convert" "$repo/convert_lora_to_gguf.py" --base "$tmp/base" --outtype f16 \
    --outfile "$tmp/adapter.gguf" outputs/adapter
  test -s "$tmp/adapter.gguf"
  mv "$tmp/adapter.gguf" outputs/adapter.gguf
fi
if [[ "$mode" != adapter ]]; then
  "$convert" "$repo/convert_hf_to_gguf.py" "$tmp/merged" --outtype f16 --outfile "$tmp/f16.gguf"
  "$bin/llama-quantize" "$tmp/f16.gguf" "$tmp/merged-Q4_K_M.gguf" Q4_K_M
  test -s "$tmp/merged-Q4_K_M.gguf"
  mv "$tmp/merged-Q4_K_M.gguf" outputs/merged-Q4_K_M.gguf
fi
sha256sum outputs/*.gguf
