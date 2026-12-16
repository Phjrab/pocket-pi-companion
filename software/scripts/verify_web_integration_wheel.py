#!/usr/bin/env python3
"""Build the web wheel in a temporary directory, then smoke-test the installed wheel."""

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import zipfile


SOFTWARE = Path(__file__).resolve().parents[1]
PROBE = r'''
import json
from pathlib import Path
import sys


def reject_tk(event, arguments):
    if event == 'import' and arguments[0] in {'tkinter', '_tkinter'}:
        raise AssertionError(f'Web runtime attempted to import {arguments[0]}')


sys.addaudithook(reject_tk)
from pocket_pi.web.application import create_app
import pocket_pi.web.application as application

if not Path(application.__file__).resolve().is_relative_to(Path(sys.argv[1]).resolve()):
    raise AssertionError('Smoke test imported a package outside the wheel install')

app = create_app({
    'TESTING': True, 'DEVICE_MODE': 'none', 'CAMERA_DEVICE': None,
    'POCKET_PROFILE': None, 'POCKET_SETTINGS': None, 'ORIGINALS_ROOT': None,
    'STUDY_API_KEY': None, 'STUDY_MODEL': None, 'DESK_MATE_EXHIBIT_ROOT': None,
})
try:
    client = app.test_client()
    routes = ['/', '/api/state', '/api/devices/status',
              '/static/characters/stage.mjs', '/static/study/study.mjs',
              '/static/tools/tools.mjs', '/desk-mate-exhibit/index.html',
              '/desk-mate-exhibit/season-layout.mjs', '/desk-mate-exhibit/season-renderer.mjs', *sys.argv[2:]]
    for route in routes:
        response = client.get(route)
        if response.status_code != 200 or not response.get_data():
            raise AssertionError(f'GET {route} returned {response.status_code} or an empty body')
    if client.get('/api/state').json['character_id'] != 'chiikawa':
        raise AssertionError('Unexpected default character in the installed wheel')
    print(json.dumps({'checked_routes': sorted(set(routes)), 'tk_imported': False}))
finally:
    app.extensions['desk'].close()
'''


def run(arguments, *, cwd, env=None):
    child_env = (os.environ if env is None else env).copy()
    child_env.update(PYTHONIOENCODING='utf-8', PYTHONUTF8='1')
    return subprocess.run([sys.executable, *arguments], cwd=cwd, env=child_env, check=True,
                          text=True, encoding='utf-8', stdout=subprocess.PIPE).stdout


def verify():
    with tempfile.TemporaryDirectory(prefix='pocket-pi-wheel-') as directory:
        root = Path(directory)
        source = root / 'source'
        source.mkdir()
        for filename in ('pyproject.toml', 'README.md'):
            shutil.copy2(SOFTWARE / filename, source / filename)
        shutil.copytree(SOFTWARE / 'pocket_pi', source / 'pocket_pi',
                        ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))

        wheels = root / 'wheels'
        run(['-m', 'pip', 'wheel', '--no-deps', '--no-build-isolation', '--no-index',
             '--wheel-dir', str(wheels), str(source)], cwd=root)
        wheel, = wheels.glob('*.whl')
        web = source / 'pocket_pi' / 'web'
        web_data = {path.relative_to(source).as_posix() for folder in ('templates', 'static')
                    for path in (web / folder).rglob('*') if path.is_file()}
        with zipfile.ZipFile(wheel) as archive:
            missing = web_data - set(archive.namelist())
            if missing or 'pocket_pi/web/templates/index.html' not in web_data:
                raise AssertionError(f'Web wheel data incomplete: {sorted(missing)}')
            entry_points, = [path for path in archive.namelist() if path.endswith('/entry_points.txt')]
            if b'pocket_pi.web.application:main' not in archive.read(entry_points):
                raise AssertionError('Web console entry point missing from wheel')

        install = root / 'install'
        run(['-m', 'pip', 'install', '--no-deps', '--no-index', '--target', str(install),
             str(wheel)], cwd=root)
        environment = os.environ.copy()
        inherited = environment.get('PYTHONPATH')
        environment['PYTHONPATH'] = os.pathsep.join([str(install), inherited] if inherited else [str(install)])
        environment.pop('DISPLAY', None)
        environment.pop('WAYLAND_DISPLAY', None)
        static_routes = sorted('/' + path.removeprefix('pocket_pi/web/') for path in web_data
                               if path.startswith('pocket_pi/web/static/ui/') and path.endswith(('.css', '.mjs')))
        probe = json.loads(run(['-c', PROBE, str(install), *static_routes], cwd=root, env=environment))
        return {'wheel': wheel.name, 'web_data_files': len(web_data), **probe}


if __name__ == '__main__':
    print(json.dumps(verify(), indent=2))
