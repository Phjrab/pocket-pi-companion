"""Check a standalone training bundle before and after installing PyTorch."""

import argparse
import csv
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys


def system_name():
    system = platform.system()
    if system == "Linux" and "microsoft" in platform.release().lower():
        return "WSL2" if "wsl2" in platform.release().lower() else "WSL"
    return system


def recommend(mib):
    # NVIDIA reserves some memory, so nominal capacities report slightly less.
    if mib >= 11 * 1024:
        return "12GB 이상 권장값  batch_size=4  grad_accum=4  max_seq_len=1024"
    if mib >= 7 * 1024:
        return "8GB 권장값  batch_size=2  grad_accum=8  max_seq_len=768"
    return "8GB 미만입니다. 8GB 이상 GPU를 선택하거나 CPU에서 --dry-run만 실행하세요."


def smi(*args):
    return subprocess.check_output(
        ["nvidia-smi", *args], text=True, stderr=subprocess.STDOUT,
        timeout=15, errors="replace",
    )


def show_gpus():
    rows = smi("--query-gpu=name,memory.total,driver_version", "--format=csv,noheader,nounits")
    if not rows.strip():
        raise ValueError("GPU를 찾지 못했습니다.")
    for name, memory, driver in csv.reader(rows.splitlines(), skipinitialspace=True):
        mib = int(memory)
        print(f"GPU {name} · VRAM {mib} MiB · NVIDIA 드라이버 {driver}")
        print(recommend(mib))
    match = re.search(r"CUDA Version:\s*([\d.]+)", smi())
    print("드라이버 지원 CUDA", match[1] if match else "표시되지 않음")


def show_torch():
    import torch

    available = torch.cuda.is_available()
    print(f"PyTorch {torch.__version__} · 빌드 CUDA {torch.version.cuda} · CUDA 사용 가능 {available}")
    if not available:
        print("CUDA용 torch를 다시 설치하고 드라이버와 CUDA_VISIBLE_DEVICES를 확인하세요.")
        return False
    device = torch.cuda.get_device_properties(torch.cuda.current_device())
    print("학습 GPU", device.name, recommend(device.total_memory // (1024 ** 2)))
    bf16 = torch.cuda.is_bf16_supported(including_emulation=False)
    print("하드웨어 bf16 지원", bf16)
    if not bf16:
        print("bf16 지원 GPU를 선택하거나 config.yaml에서 bf16을 false로 바꿔 fp16으로 학습하세요.")
    return bf16


def main(argv=None):
    parser = argparse.ArgumentParser(description="Ubuntu 학습 PC 점검")
    parser.add_argument("--preflight", action="store_true", help="패키지 설치 전 torch 검사 생략")
    args = parser.parse_args(argv)
    os_name = system_name()
    print(f"환경 {os_name} ({platform.release()}) · Python {platform.python_version()}")
    ready = os_name in ("Linux", "WSL2")
    if os_name == "Linux":
        print("README_TRAIN.md의 Ubuntu 절을 따르세요.")
    elif os_name == "WSL2":
        print("README_TRAIN.md의 WSL2 절을 확인한 뒤 Ubuntu 순서를 따르세요.")
    elif os_name in ("Windows", "WSL"):
        print("README_TRAIN.md의 Windows 절에서 WSL2 Ubuntu 설정을 확인하세요.")
    else:
        print("실제 학습은 README_TRAIN.md의 Ubuntu 환경에서 진행하세요.")
    if sys.version_info[:2] != (3, 11):
        print("고정한 의존성에 맞춰 Python 3.11 가상환경을 권장합니다.")
    free = shutil.disk_usage(Path(__file__).resolve().parent).free / (1024 ** 3)
    print(f"묶음 디스크 여유 {free:.1f} GiB")
    if free < 20:
        print("모델과 변환 파일을 위해 최소 20 GiB 여유를 권장합니다. 공간을 확보하세요.")
    try:
        show_gpus()
    except (OSError, ValueError, csv.Error, subprocess.SubprocessError) as error:
        print(f"nvidia-smi 확인 실패 ({error}). NVIDIA 드라이버 설치와 GPU 연결을 확인하세요.")
        ready = False
    if args.preflight:
        print("설치 후 python check_env.py로 CUDA와 bf16 사용 가능 여부를 확인하세요.")
    else:
        try:
            ready = show_torch() and ready
        except (ImportError, OSError, RuntimeError, AttributeError, TypeError) as error:
            print(f"torch 검사 실패 ({error}). 가상환경에서 README_TRAIN.md의 설치 절차를 다시 확인하세요.")
            ready = False
    return 0 if ready else 1


if __name__ == "__main__":
    sys.exit(main())
