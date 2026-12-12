from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import check_env


class EnvironmentTest(unittest.TestCase):
    def run_probe(self, *args, memory=12288, gpu=True, bf16=True, system='Linux',
                  release='6.8.0', disk=30, missing_driver=False, missing_torch=False):
        output = StringIO()
        torch = Mock(__version__='test')
        torch.version.cuda = '12.8'
        torch.cuda.is_available.return_value = gpu
        torch.cuda.is_bf16_supported.return_value = bf16
        torch.cuda.get_device_properties.return_value = SimpleNamespace(
            name='RTX 3060', total_memory=memory * 1024 ** 2)
        smi = FileNotFoundError() if missing_driver else [
            f'NVIDIA GeForce RTX 3060, {memory}, 575.00\n', '| CUDA Version: 12.9 |']
        with (patch.object(check_env.platform, 'system', return_value=system),
              patch.object(check_env.platform, 'release', return_value=release),
              patch.object(check_env.shutil, 'disk_usage', return_value=SimpleNamespace(free=disk * 1024**3)),
              patch.object(check_env.subprocess, 'check_output', side_effect=smi),
              patch.dict(sys.modules, {'torch': None if missing_torch else torch}),
              redirect_stdout(output)):
            code = check_env.main(list(args))
        return code, output.getvalue()

    def test_ubuntu_preflight_without_torch(self):
        code, message = self.run_probe('--preflight', memory=8188, disk=12, missing_torch=True)
        self.assertEqual(code, 0)
        for text in ['Ubuntu', '8GB 권장값', 'batch_size=2', 'max_seq_len=768', '20 GiB', '575.00', '12.9']:
            self.assertIn(text, message)

    def test_twelve_gb_and_bf16(self):
        code, message = self.run_probe(memory=12287)
        self.assertEqual(code, 0)
        for text in ['12GB', 'batch_size=4', 'max_seq_len=1024', 'bf16 지원 True', '빌드 CUDA 12.8']:
            self.assertIn(text, message)

    def test_torch_errors_and_smi_failure(self):
        for kwargs, text in [({'gpu': False}, 'CUDA 사용 가능 False'),
                             ({'bf16': False}, 'bf16 지원 False'),
                             ({'missing_driver': True}, 'nvidia-smi 확인 실패'),
                             ({'missing_torch': True}, 'torch 검사 실패')]:
            with self.subTest(kwargs):
                code, message = self.run_probe(**kwargs)
                self.assertEqual(code, 1)
                self.assertIn(text, message)

    def test_windows_and_wsl(self):
        code, message = self.run_probe(system='Windows')
        self.assertEqual(code, 1)
        self.assertIn('Windows 절', message)
        code, message = self.run_probe(release='5.15.1-microsoft-standard-WSL2')
        self.assertEqual(code, 0)
        self.assertIn('WSL2 절', message)
