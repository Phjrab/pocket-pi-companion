"""Pi text-only acceptance: existing llama-server and GGUF, no installation."""
import argparse
import http.client
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from pocket_pi.voice import CancelToken, LocalLLM

HOST, PORT = '127.0.0.1', 18080
ENDPOINT = f'http://{HOST}:{PORT}/v1/chat/completions'
PROMPT = '안녕! 오늘 함께 할 수 있는 소소한 일 하나를 한국어 한 문장으로 제안해 줘.'
SYSTEM = '한국어로 친근하게 한 문장만 답하세요. 생각 과정과 마크다운은 출력하지 마세요.'


def rss(pid):
    """Linux process RSS and high-water mark; excludes child processes."""
    try:
        lines = Path(f'/proc/{pid}/status').read_text().splitlines()
        return {key: int(line.split()[1]) for line in lines
                for key in ('VmRSS', 'VmHWM') if line.startswith(key + ':')}
    except (OSError, ValueError, IndexError):
        return None


def ready(process):
    deadline = time.monotonic() + 120
    last = None
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f'llama-server exited before readiness: {process.returncode}')
        connection = http.client.HTTPConnection(HOST, PORT, timeout=1)
        try:
            connection.request('GET', '/health')
            response = connection.getresponse()
            body = response.read(4097)
            if response.status == 200 and len(body) <= 4096:
                if process.poll() is not None:
                    raise RuntimeError('llama-server exited during readiness')
                return
            last = f'HTTP {response.status}'
        except (OSError, http.client.HTTPException) as exc:
            last = type(exc).__name__
        finally:
            connection.close()
        time.sleep(.2)
    raise TimeoutError(f'Health not ready within 120 seconds ({last})')


def stop(process):
    if process.poll() is not None:
        return {'already_exited': True, 'returncode': process.returncode}
    process.terminate()
    try:
        process.wait(timeout=5)
        return {'signal': 'TERM', 'returncode': process.returncode}
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=5)
        return {'signal': 'KILL', 'returncode': process.returncode}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--server', required=True, type=Path, help='Existing local llama-server executable')
    parser.add_argument('--model', required=True, type=Path, help='Existing local Qwen3 GGUF file')
    parser.add_argument('--output', required=True, type=Path, help='New directory for result.json and server.log; must not exist')
    args = parser.parse_args(argv)
    output = args.output.expanduser().resolve()
    try:
        output.mkdir(parents=True, exist_ok=False)
    except OSError as exc:
        parser.error(f'Cannot create new output directory: {exc}')
    result = {'success': False, 'text_only': True, 'endpoint': ENDPOINT,
              'request_config': {'model': 'local', 'timeout_seconds': 20,
                                 'max_tokens': 96, 'system_prompt': SYSTEM,
                                 'prompt': PROMPT, 'history': []},
              'requests': [], 'rss_units': 'KiB', 'rss_scope': 'server process only'}
    process = None
    log = None
    started = time.monotonic()
    try:
        server, model = args.server.expanduser().resolve(), args.model.expanduser().resolve()
        if not server.is_file() or not os.access(server, os.X_OK):
            raise ValueError('--server must be an existing executable file')
        if not model.is_file() or model.stat().st_size == 0:
            raise ValueError('--model must be an existing nonempty local file')
        # Refuse an existing listener. The socket is released just before spawn;
        # llama-server's bind failure is also checked via process/readiness status.
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            probe.bind((HOST, PORT))
        command = [str(server), '-m', str(model), '--host', HOST, '--port', str(PORT),
                   '--alias', 'local', '-ngl', '0', '-t', '3', '-tb', '3', '-c', '2048', '-np', '1',
                   '--jinja', '--chat-template-kwargs', '{"enable_thinking":false}',
                   '--no-webui']
        result['command'] = command
        result['model_bytes'] = model.stat().st_size
        log = (output / 'server.log').open('xb')
        environment = dict(os.environ, HF_HUB_OFFLINE='1', HF_HUB_DISABLE_TELEMETRY='1')
        process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=log,
                                   stderr=subprocess.STDOUT, env=environment, shell=False)
        result['pid'] = process.pid
        ready_started = time.monotonic()
        ready(process)
        result['ready_elapsed_seconds'] = time.monotonic() - ready_started
        result['rss_ready'] = rss(process.pid)
        llm = LocalLLM(endpoint=ENDPOINT, model='local', timeout=20, max_tokens=96,
                       system_prompt=SYSTEM)
        for phase in ('initial', 'warm'):
            record = {'phase': phase, 'success': False}
            request_started = time.monotonic()
            try:
                if process.poll() is not None:
                    raise RuntimeError(f'llama-server exited: {process.returncode}')
                record['reply'] = llm.reply(PROMPT, CancelToken())
                record['success'] = True
            except Exception as exc:
                record['error'] = f'{type(exc).__name__}: {exc}'
            finally:
                record['elapsed_seconds'] = time.monotonic() - request_started
                record['rss_after'] = rss(process.pid)
                result['requests'].append(record)
        result['success'] = all(item['success'] for item in result['requests'])
    except (Exception, KeyboardInterrupt) as exc:
        result['error'] = f'{type(exc).__name__}: {exc}'
    finally:
        if process is not None:
            result['rss_before_stop'] = rss(process.pid)
            try:
                result['shutdown'] = stop(process)
            except Exception as exc:
                result['success'] = False
                result['shutdown_error'] = f'{type(exc).__name__}: {exc}'
        if log is not None:
            log.close()
        result['total_elapsed_seconds'] = time.monotonic() - started
        with (output / 'result.json').open('x', encoding='utf-8') as destination:
            json.dump(result, destination, ensure_ascii=False, indent=2)
            destination.write('\n')
    print(json.dumps({'success': result['success'], 'result': str(output / 'result.json')}, ensure_ascii=False))
    return 0 if result['success'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
