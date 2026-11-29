#!/usr/bin/env python3
"""Start an existing local llama-server for one sensor-free HDMI chat session."""
import argparse
import configparser
import http.client
import json
import math
import os
from pathlib import Path
import secrets
import shlex
import signal
import socket
import subprocess
import sys
import time
import stat
from contextlib import contextmanager

HOST, PORT = '127.0.0.1', 18080
ENDPOINT = f'http://{HOST}:{PORT}/v1/chat/completions'
IBUS_PROBE = ('/usr/bin/ibus', 'list-engine', '--name-only')
IBUS_STARTUP_TIMEOUT = 5


class AlreadyRunning(RuntimeError):
    pass


@contextmanager
def instance_lock():
    import fcntl
    runtime = os.environ.get('XDG_RUNTIME_DIR')
    if not runtime or not Path(runtime).is_absolute():
        raise RuntimeError('A private XDG_RUNTIME_DIR is required')
    directory = Path(runtime)
    info = directory.lstat()
    if not stat.S_ISDIR(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
        raise RuntimeError('XDG_RUNTIME_DIR must be owned by this user and private')
    fd = os.open(directory / 'pocket-pi-local-chat.lock', os.O_RDWR | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    try:
        info = os.fstat(fd)
        if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077 or info.st_nlink != 1:
            raise RuntimeError('Unsafe launcher lock file')
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as exc:
            raise AlreadyRunning('Pocket Pi is already running. Return to its existing window.') from exc
        yield
    finally:
        # Keep the inode: unlinking would let two processes lock different files.
        os.close(fd)


def notify(message):
    """Bounded touch-friendly notification; no exception payloads or arguments."""
    print(message, file=sys.stderr)
    root = None
    try:
        import tkinter as tk
        root = tk.Tk()
        root.title('Pocket Pi')
        root.geometry('640x240')
        tk.Label(root, text=message, wraplength=590, font=('TkDefaultFont', 16), padx=20, pady=20).pack(fill='both', expand=True)
        tk.Button(root, text='닫기 / Close', command=root.destroy, font=('TkDefaultFont', 16), height=2).pack(fill='x')
        root.after(30000, root.destroy)
        root.mainloop()
    except Exception:
        pass
    finally:
        if root is not None:
            try:
                root.destroy()
            except Exception:
                pass


class LoadingWindow:
    def __init__(self):
        import tkinter as tk
        self.cancelled = False
        self.root = tk.Tk()
        self.root.title('Pocket Pi')
        self.root.geometry('640x240')
        tk.Label(self.root, text='로컬 모델을 불러오는 중…\nLoading local model (up to 120 seconds)',
                 font=('TkDefaultFont', 16), wraplength=600).pack(fill='both', expand=True)
        tk.Button(self.root, text='취소 / Cancel', font=('TkDefaultFont', 16), height=2,
                  command=self.cancel).pack(fill='x')
        self.root.protocol('WM_DELETE_WINDOW', self.cancel)
        self.update()

    def cancel(self):
        self.cancelled = True

    def update(self):
        self.root.update()
        if self.cancelled:
            raise KeyboardInterrupt()

    def close(self):
        self.root.destroy()


def validate(args):
    for name in ('server', 'model', 'config', 'assets'):
        setattr(args, name, getattr(args, name).expanduser().resolve())
    if not args.server.is_file() or not os.access(args.server, os.X_OK):
        raise ValueError('--server must be an existing executable')
    if not args.model.is_file() or not args.model.stat().st_size:
        raise ValueError('--model must be an existing nonempty GGUF file')
    if not args.assets.is_dir():
        raise ValueError('--assets must be an existing original asset directory')
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from pocket_pi.voice import validate_text_chat_config, validate_voice_config
    replay = getattr(args, 'sensor_replay', None)
    speed = getattr(args, 'replay_speed', 1.0)
    if replay is not None:
        if not replay.is_file() or not math.isfinite(speed) or speed <= 0:
            raise ValueError('Sensor replay needs a readable JSONL file and a positive finite speed')
    elif speed != 1:
        raise ValueError('--replay-speed requires --sensor-replay')
    config = json.loads(args.config.read_text(encoding='utf-8'))
    if not isinstance(config, dict):
        raise ValueError('Config must be an object')
    if config.get('peripherals') != {}:
        raise ValueError('Launcher requires peripherals: {}')
    validate_voice_config(config.get('voice', {}), config.get('audio', {}))
    validate_text_chat_config(config.get('text_chat', {}))
    chat = config.get('text_chat', {})
    if chat.get('enabled') is not True or chat.get('endpoint') != ENDPOINT or chat.get('model', 'local') != 'local':
        raise ValueError('text_chat must be enabled with endpoint ' + ENDPOINT + ' and model local')


def require_free_port():
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            # Match llama-server's Linux/macOS rebind after a clean shutdown.
            # listen() also checks for a live listener on this address.
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            probe.bind((HOST, PORT))
            probe.listen(1)
    except OSError as exc:
        message = f'Local port {PORT} is unavailable. Close the program using it before retrying.'
        print(message, file=sys.stderr)
        raise RuntimeError(message) from exc


def ready(process, timeout=120, progress=None):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if progress:
            progress()
        if process.poll() is not None:
            raise RuntimeError('Local model server exited before readiness')
        connection = http.client.HTTPConnection(HOST, PORT, timeout=min(1, max(.01, deadline-time.monotonic())))
        try:
            connection.request('GET', '/health')
            response = connection.getresponse()
            if response.status == 200 and len(response.read(4097)) <= 4096:
                if process.poll() is not None:
                    raise RuntimeError('Local model server exited during readiness')
                return
        except (OSError, http.client.HTTPException):
            pass
        finally:
            connection.close()
        time.sleep(min(.2, max(0, deadline-time.monotonic())))
    raise TimeoutError('Local model server was not ready within 120 seconds')


def stop(process):
    if process.poll() is not None:
        process.wait(timeout=5)
        return
    try:
        process.terminate()
    except ProcessLookupError:
        pass
    try:
        process.wait(timeout=5)
    except subprocess.TimeoutExpired:
        try:
            process.kill()
        except ProcessLookupError:
            pass
        process.wait(timeout=5)


def ibus_start_command():
    """Recognize the installed opt-in, then use the panel shipped with this launcher."""
    home = Path.home().resolve()
    config_home = Path(os.environ.get('XDG_CONFIG_HOME', ''))
    if not config_home.is_absolute():
        config_home = home / '.config'
    entry = config_home / 'autostart/pocket-pi-ibus.desktop'
    try:
        if not entry.is_relative_to(home) or entry.resolve(strict=True) != entry:
            return None
        fd = os.open(entry, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
        with os.fdopen(fd, 'rb') as stream:
            info = os.fstat(fd)
            if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o002:
                return None
            content = stream.read(16385)
        if len(content) > 16384:
            return None
        desktop = configparser.ConfigParser(interpolation=None)
        desktop.read_string(content.decode('utf-8'))
        section = desktop['Desktop Entry']
        if (section.get('Type') != 'Application' or section.getboolean('Hidden', fallback=False)
                or section.getboolean('DBusActivatable', fallback=False)):
            return None
        daemon = ('/usr/bin/ibus-daemon', '--daemonize', '--xim')
        legacy_panel = home / 'pocket-pi-validation-20261114/software/scripts/ibus_layout_panel.py'
        panel = Path(__file__).resolve().with_name('ibus_layout_panel.py')
        configured = tuple(shlex.split(section.get('Exec', '')))
        if configured not in [(*daemon, f'--panel=/usr/bin/python3 {path}', '--emoji-extension=disable')
                              for path in (legacy_panel, panel)]:
            return None
        if panel.is_file() and not panel.is_symlink():
            # ibus-daemon tokenizes the panel argument itself. Only this release's
            # path enters it, including when the user entry is group-writable.
            return (*daemon, '--panel=/usr/bin/python3 ' + shlex.quote(str(panel)), '--emoji-extension=disable')
    except (OSError, RuntimeError, configparser.Error, KeyError, ValueError):
        pass
    return None


def restore_hangul(invoke, address):
    # Pin both reads and the write to this launch's bus. A concurrently started
    # daemon can win normal session discovery, but cannot receive this command.
    engine = ('/usr/bin/ibus', 'engine')
    environment = dict(os.environ, IBUS_ADDRESS=address, LC_ALL='C')

    def no_engine():
        result = invoke(engine, capture=True, env=environment)
        return (result.returncode == 1 and not result.stdout.strip()
                and b'No engine is set.' in result.stderr.splitlines())

    if not no_engine():
        return
    settings = ('/usr/bin/gsettings', 'get', 'org.freedesktop.ibus.general')
    preload = invoke((*settings, 'preload-engines'), capture=True)
    if preload.returncode != 0 or preload.stdout.strip() != b"['hangul']":
        return
    order = invoke((*settings, 'engines-order'), capture=True)
    if order.returncode == 0 and order.stdout.strip() in (b'@as []', b'[]', b"['hangul']") and no_engine():
        invoke((*engine, 'hangul'), env=environment)


def recover_ibus(progress=None):
    """Give the existing user autostart entry one chance to restore IBus."""
    if not sys.platform.startswith('linux') or not os.environ.get('DISPLAY'):
        return
    deadline = time.monotonic() + IBUS_STARTUP_TIMEOUT

    def invoke(argv, *, capture=False, env=None):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError()
        return subprocess.run(argv, stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE if capture else subprocess.DEVNULL,
                              stderr=subprocess.PIPE if capture else subprocess.DEVNULL,
                              env=env, timeout=min(1, remaining))

    try:
        # Listing engines checks the bus even if no global engine is selected.
        # A timeout or a missing executable does not establish that IBus is absent.
        if invoke(IBUS_PROBE).returncode != 1:
            return
        command = ibus_start_command()
        if command is None:
            return
        # IBus publishes this socket by its usual session discovery mechanism.
        # Respect a session that already specifies its own fixed bus address.
        address = None
        if not os.environ.get('IBUS_ADDRESS'):
            address = 'unix:abstract=pocket-pi-ibus-' + secrets.token_hex(16)
            command = (*command, '--address=' + address)
        if invoke(command).returncode != 0:
            return
        xim_probe = ('/usr/bin/xprop', '-root', 'XIM_SERVERS')
        check_xim = os.access(xim_probe[0], os.X_OK)
        while time.monotonic() < deadline:
            if progress:
                progress()
            status = invoke(IBUS_PROBE).returncode
            if status not in (0, 1):
                return
            if status == 0:
                # The IBus bus can answer before the separate XIM server registers.
                if not check_xim:
                    break
                xim = invoke(xim_probe, capture=True)
                if xim.returncode == 0 and b'@server=ibus' in xim.stdout.replace(b',', b' ').split():
                    break
            time.sleep(min(.15, max(0, deadline - time.monotonic())))
        else:
            return
        if address:
            restore_hangul(invoke, address)
    except (OSError, subprocess.TimeoutExpired):
        # Input recovery is optional. Keep the normal app startup on failure.
        return


def run(args, app_main):
    validate(args)  # Validate all user paths and the endpoint before spawning.
    require_free_port()
    use_ibus = getattr(args, 'input_method', None) == 'ibus'
    if use_ibus:
        os.environ['XMODIFIERS'] = '@im=ibus'
    command = [str(args.server), '-m', str(args.model), '--host', HOST, '--port', str(PORT),
               '--alias', 'local', '-ngl', '0', '-t', '3', '-tb', '3', '-c', '2048', '-np', '1',
               '--jinja', '--chat-template-kwargs', '{"enable_thinking":false}', '--no-webui']
    process = None
    loading = None
    try:
        if getattr(args, 'desktop_notify', False):
            loading = LoadingWindow()
        print('Loading local model (up to 120 seconds). Opening the configured chat profile.', flush=True)
        process = subprocess.Popen(command, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL, shell=False,
                                   env=dict(os.environ, HF_HUB_OFFLINE='1', HF_HUB_DISABLE_TELEMETRY='1'))
        ready(process, progress=loading.update if loading else None)
        if use_ibus:
            recover_ibus(progress=loading.update if loading else None)
        if loading:
            loading.close()
            loading = None
        print('Local model ready. Opening HDMI app.', flush=True)
        argv = ['--mode', 'hdmi', '--config', str(args.config), '--assets', str(args.assets),
                '--settings', str(args.settings.expanduser()), '--window-size', args.window_size]
        if getattr(args, 'sensor_replay', None) is not None:
            argv.extend(('--sensor-replay', str(args.sensor_replay.resolve()),
                         '--replay-speed', str(getattr(args, 'replay_speed', 1.0))))
        if args.fullscreen:
            argv.append('--fullscreen')
        if getattr(args, 'original_ascii_assets', None):
            argv.extend(('--original-ascii-assets', str(args.original_ascii_assets.expanduser().absolute())))
        if getattr(args, 'ascii_cache', None):
            argv.extend(('--ascii-cache', str(args.ascii_cache.expanduser().absolute())))
        if getattr(args, 'three_d_assets', None):
            argv.extend(('--three-d-assets', str(args.three_d_assets)))
        return app_main(argv)
    finally:
        try:
            if process is not None:
                stop(process)
        finally:
            if loading:
                loading.close()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ('server', 'model', 'config', 'assets', 'settings'):
        parser.add_argument('--' + name, required=True, type=Path)
    parser.add_argument('--desktop-notify', action='store_true', help='Show a loading window for desktop shortcut startup')
    parser.add_argument('--input-method', choices=['ibus'], help='Use IBus XIM and recover it from the existing Pocket Pi user entry')
    parser.add_argument('--fullscreen', action='store_true')
    parser.add_argument('--original-ascii-assets', type=Path, help='Private offline publisher ASCII asset directory')
    parser.add_argument('--ascii-cache', type=Path, help='Optional prepared ASCII cache for this deployment')
    parser.add_argument('--three-d-assets', type=Path, help='Optional reviewed private 3D GLB/vendor root')
    parser.add_argument('--sensor-replay', type=Path, help='Play a JSONL v1 sensor log alongside local chat')
    parser.add_argument('--replay-speed', type=float, default=1.0)
    parser.add_argument('--window-size', default='1280x800')
    args = parser.parse_args(argv)
    # App.main performs further UI/config validation; reject malformed geometry
    # here too so it cannot cause unnecessary server startup.
    try:
        width, height = map(int, args.window_size.lower().split('x'))
        if not (320 <= width <= 7680 and 240 <= height <= 4320):
            raise ValueError()
    except ValueError:
        parser.error('--window-size must be WIDTHxHEIGHT in 320x240..7680x4320')
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    previous = {}
    interrupt_received = False

    def interrupted(signum, frame):
        nonlocal interrupt_received
        if not interrupt_received:
            interrupt_received = True
            raise KeyboardInterrupt()

    try:
        for signum in (signal.SIGTERM, signal.SIGINT):
            previous[signum] = signal.signal(signum, interrupted)
        from pocket_pi.app import main as app_main
        with instance_lock():
            status = run(args, app_main)
        if isinstance(status, int) and status != 0:
            notify('Pocket Pi could not complete startup. Check app configuration and graphical session.')
        return status if isinstance(status, int) else 0
    except AlreadyRunning:
        notify('Pocket Pi is already running. Return to its existing window.')
        return 1
    except KeyboardInterrupt:
        print('Local chat interrupted; owned server cleanup requested.', file=sys.stderr)
        return 130
    except Exception as exc:
        # Exception payloads from app/network layers may contain conversation text.
        if isinstance(exc, (ValueError, FileNotFoundError, json.JSONDecodeError)):
            notify('Local chat setup failed. Check paths and the required text_chat configuration.')
        else:
            notify('Local chat failed. Check model compatibility, port 18080, private runtime directory and graphical session.')
        return 1
    finally:
        for signum, handler in previous.items():
            signal.signal(signum, handler)


if __name__ == '__main__':
    raise SystemExit(main())
