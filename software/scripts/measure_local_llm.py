#!/usr/bin/env python3
"""Opt-in, bounded local-only Pi benchmark using an existing model and binary.

Uses a new output directory, an owned loopback server and fixed synthetic text.
Never reads app credentials/history or reuses/stops another running server.
"""
import argparse
from datetime import datetime, timezone
import http.client
import json
import os
from pathlib import Path
import socket
import signal
import subprocess
import sys
import threading
import time

SOFTWARE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SOFTWARE))
from pocket_pi.state import CHARACTERS
from pocket_pi.dialogue import persona_prompt


def benchmark_prompts(path):
    """Use the shipped product roster and take prompt text from the requested file."""
    shipped = json.loads((SOFTWARE / 'pocket_pi/config/personas.json').read_text(encoding='utf-8'))
    personas = json.loads(path.read_text(encoding='utf-8'))
    prompts = {}
    for character in shipped:
        if character in CHARACTERS:
            if 'system_prompt' not in personas[character]:
                raise KeyError(f'Missing system_prompt for {character}')
            prompts[character] = persona_prompt(personas, character)
    if not prompts:
        raise ValueError('No shipped personas in the product registry')
    return prompts


def machine_sample(pid=None):
    sample = {'monotonic_seconds': time.monotonic()}
    for name, path in [('temperature_c', '/sys/class/thermal/thermal_zone0/temp'),
                       ('cpu0_frequency_khz', '/sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq')]:
        try:
            value = int(Path(path).read_text())
            sample[name] = value / 1000 if name == 'temperature_c' else value
        except (OSError, ValueError):
            pass
    try:
        sample['throttled'] = subprocess.check_output(['vcgencmd', 'get_throttled'], text=True, timeout=2).strip()
    except (OSError, subprocess.SubprocessError):
        pass
    for name, path in [('memory', Path('/proc/meminfo')), ('process', Path(f'/proc/{pid}/status'))]:
        if name == 'process' and pid is None:
            continue
        try:
            sample[name] = {line.split(':')[0]: line.split(':', 1)[1].strip()
                            for line in path.read_text().splitlines()
                            if line.split(':')[0] in ('MemAvailable', 'SwapFree', 'VmRSS', 'VmHWM')}
        except OSError:
            pass
    return sample


def stream_request(port, payload, *, host='127.0.0.1', deadline_seconds=90):
    start = time.monotonic()
    connection = http.client.HTTPConnection(host, port, timeout=min(45, deadline_seconds))
    record = {'first_text_seconds': None, 'usage': None, 'timings': None,
              'reply': '', 'finish_reason': None}
    total_bytes = 0
    timer = None
    try:
        connection.request('POST', '/v1/chat/completions', json.dumps(payload).encode(), {'Content-Type': 'application/json'})
        transport = connection.sock

        def expire():
            # A trickling line can evade a per-read socket timeout. Shutdown
            # this request's socket at the absolute deadline as well.
            try:
                transport.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass

        timer = threading.Timer(max(.001, deadline_seconds-(time.monotonic()-start)), expire)
        timer.daemon = True
        timer.start()
        response = connection.getresponse()
        if response.status != 200:
            raise RuntimeError(f'Local HTTP status {response.status}')
        while True:
            remaining = deadline_seconds - (time.monotonic() - start)
            if remaining <= 0:
                raise TimeoutError('Local generation deadline')
            transport.settimeout(min(45, remaining))
            line = response.readline(65537)
            total_bytes += len(line)
            if total_bytes > 2_000_000 or len(line) > 65536:
                raise ValueError('Response exceeded bounds')
            if not line:
                raise RuntimeError('Stream ended before completion marker')
            if not line.startswith(b'data: '):
                continue
            data = line[6:].strip()
            if data == b'[DONE]':
                break
            event = json.loads(data)
            if event.get('usage'):
                record['usage'] = event['usage']
            if event.get('timings'):
                record['timings'] = event['timings']
            for choice in event.get('choices', []):
                delta = choice.get('delta', {}).get('content') or ''
                if delta:
                    if record['first_text_seconds'] is None:
                        record['first_text_seconds'] = time.monotonic() - start
                    record['reply'] += delta
                if choice.get('finish_reason'):
                    record['finish_reason'] = choice['finish_reason']
        record['elapsed_seconds'] = time.monotonic() - start
        if record['elapsed_seconds'] > deadline_seconds:
            raise TimeoutError('Local generation deadline')
        record['stream_completed'] = True
        if record['finish_reason'] == 'length':
            record['answer_status'] = 'truncated'
        elif record['finish_reason'] == 'stop' and record['reply'].strip():
            record['answer_status'] = 'complete'
        else:
            record['answer_status'] = 'incomplete'
        return record
    finally:
        if timer is not None:
            timer.cancel()
            timer.join(timeout=1)
        connection.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--server', type=Path, required=True)
    parser.add_argument('--model', type=Path, required=True)
    parser.add_argument('--personas', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--port', type=int, default=18081)
    parser.add_argument('--rounds', type=int, choices=(1, 2, 3), default=1)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=False)
    if not args.server.is_file() or not args.model.is_file():
        raise ValueError('Existing server and model required')
    with socket.socket() as probe:
        probe.bind(('127.0.0.1', args.port))
    result = {'status': 'failed', 'measurement_status': 'failed',
              'scope': 'CPU-only local model; fixed synthetic prompt; raw SSE without Usagi grammar or app validation',
              'model_bytes': args.model.stat().st_size, 'requests': [], 'samples': [],
              'cache_note': 'Fresh owned server; OS file cache is not flushed. Another existing app may remain idle.'}
    done = threading.Event()
    process = monitor = None
    interrupted = False

    def interrupt(signum, frame):
        nonlocal interrupted
        if not interrupted:
            interrupted = True
            raise KeyboardInterrupt('Measurement interrupted')

    previous = signal.signal(signal.SIGTERM, interrupt)
    try:
        prompts = benchmark_prompts(args.personas)
        result['characters'] = list(prompts)
        initial = machine_sample()
        if 'temperature_c' not in initial:
            raise RuntimeError('Temperature monitoring unavailable')
        if initial['temperature_c'] >= 80:
            raise RuntimeError('Device already at thermal limit')
        command = [str(args.server), '-m', str(args.model), '--host', '127.0.0.1', '--port', str(args.port),
                   '--alias', 'local', '-ngl', '0', '-t', '3', '-tb', '3', '-c', '2048', '-np', '1',
                   '--jinja', '--chat-template-kwargs', '{"enable_thinking":false}', '--no-webui']
        result['command'] = command
        start = time.monotonic()
        process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                   env=dict(os.environ, HF_HUB_OFFLINE='1', HF_HUB_DISABLE_TELEMETRY='1'))

        def sample_loop():
            while not done.is_set():
                sample = machine_sample(process.pid)
                result['samples'].append(sample)
                if 'temperature_c' not in sample:
                    result['thermal_monitor_error'] = True
                    process.terminate()
                    return
                if sample['temperature_c'] >= 80:
                    result['thermal_abort'] = True
                    process.terminate()
                    return
                done.wait(1)

        monitor = threading.Thread(target=sample_loop, daemon=True)
        monitor.start()
        while time.monotonic() - start < 120:
            if process.poll() is not None:
                raise RuntimeError('Owned server exited')
            connection = http.client.HTTPConnection('127.0.0.1', args.port, timeout=1)
            try:
                connection.request('GET', '/health')
                response = connection.getresponse()
                if response.status == 200 and len(response.read(4097)) <= 4096:
                    if process.poll() is not None:
                        raise RuntimeError('Owned server exited during readiness')
                    break
            except (OSError, http.client.HTTPException):
                pass
            finally:
                connection.close()
            time.sleep(.2)
        else:
            raise TimeoutError('Server readiness deadline')
        result['load_ready_seconds'] = time.monotonic() - start
        for round_index, character in [(i, c) for i in range(args.rounds) for c in prompts]:
            payload = {'model': 'local', 'messages': [
                {'role': 'system', 'content': prompts[character]},
                {'role': 'user', 'content': '안녕! 오늘 할 수 있는 작은 일 하나를 짧게 추천해 줘.'}],
                'temperature': 0, 'seed': 42, 'max_tokens': 96, 'stream': True,
                'stream_options': {'include_usage': True}}
            started_at = datetime.now(timezone.utc).isoformat()
            record = stream_request(args.port, payload)
            record.update(character=character, round=round_index+1, started_at_utc=started_at,
                          finished_at_utc=datetime.now(timezone.utc).isoformat(), request=payload)
            result['requests'].append(record)
        result['measurement_status'] = 'completed'
        result['status'] = ('passed' if all(record['answer_status'] == 'complete' for record in result['requests'])
                            else 'incomplete')
    except BaseException as exc:
        result['error'] = f'{type(exc).__name__}: {exc}'
    finally:
        if process is not None:
            if process.poll() is None:
                process.terminate()
            try:
                process.wait(timeout=8)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=3)
            result['owned_server_stopped'] = process.poll() is not None
        done.set()
        if monitor is not None:
            monitor.join(timeout=3)
        if result.get('thermal_monitor_error') or result.get('thermal_abort'):
            result['status'] = 'failed'
        result['answer_counts'] = {status: sum(record['answer_status'] == status for record in result['requests'])
                                   for status in ('complete', 'truncated', 'incomplete')}
        signal.signal(signal.SIGTERM, previous)
        (args.output / 'result.json').write_text(json.dumps(result, ensure_ascii=False, indent=2) + '\n')
    print(json.dumps({key: result[key] for key in
                      ('status', 'measurement_status', 'answer_counts', 'load_ready_seconds', 'error') if key in result}))
    return 0 if result['status'] == 'passed' else 1


if __name__ == '__main__':
    raise SystemExit(main())
