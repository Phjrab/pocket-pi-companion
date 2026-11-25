"""Install and serve a byte-verified, private copy of miya__dev's original ASCII art."""
import argparse
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import shutil
import tempfile
from urllib.request import urlopen
from zipfile import ZipFile

ZIP_URL = 'https://miya-prompts.pages.dev/ascii/ascii-meokjakgwi-code.zip'
INDEX_URL = 'https://miya-prompts.pages.dev/ascii-chiikawa'
PAGE_URL = 'https://miya-prompts.pages.dev/ascii/chiikawa.html'
ZIP_NAME = 'ascii-meokjakgwi-code.zip'
ZIP_SHA256 = 'fa2c7ace7fdfc8a1847dfca605a9ff921c4ad04bf343961c49619750394d1809'
HTML_SHA256 = '3b915a52de44358b72386b40adc281f95c15f9841336f4732df788338491a357'
ZIP_LIMIT = 1024 * 1024
SOURCE_MEMBERS = ('README.txt', 'chiikawa/index.html', 'chiikawa/drawing.js',
                  'chiikawa/chiikawa.js', 'chiikawa/template.html', 'chiikawa/build.mjs')

HTML = 'text/html; charset=utf-8'
JS = 'text/javascript; charset=utf-8'


def digest(data):
    return hashlib.sha256(data).hexdigest()


def _read(path, limit):
    with path.open('rb') as stream:
        data = stream.read(limit + 1)
    if len(data) > limit:
        raise ValueError('Original ASCII asset exceeds size limit')
    return data


def _originals(archive):
    if len(archive) > ZIP_LIMIT or digest(archive) != ZIP_SHA256:
        raise ValueError('Creator ZIP SHA-256 does not match the reviewed archive')
    # The digest is checked before ZIP decoding. Read only the explicit members.
    with ZipFile(BytesIO(archive)) as zip_file:
        originals = {name: zip_file.read(name) for name in SOURCE_MEMBERS}
    if digest(originals['chiikawa/index.html']) != HTML_SHA256:
        raise ValueError('Creator Chiikawa HTML does not match the reviewed page')
    return originals


def install(root, archive):
    originals = _originals(archive)
    target = Path(root).expanduser()
    target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if target.exists() or target.is_symlink():
        raise FileExistsError(f'Original ASCII directory already exists: {target}')
    temporary = Path(tempfile.mkdtemp(prefix='.reference-', dir=target.parent))
    try:
        (temporary / 'chiikawa').mkdir(mode=0o700)
        files = {ZIP_NAME: archive, **originals}
        for name, data in files.items():
            with open(temporary / name, 'xb', opener=_private_file) as stream:
                stream.write(data)
        metadata = {
            'creator': 'miya__dev',
            'source': {'archive': ZIP_URL, 'public_page': PAGE_URL, 'download_page': INDEX_URL},
            'files_sha256': {name: digest(data) for name, data in files.items()},
            'enabled_characters': ['chiikawa'],
            'conditions': {'verbatim': 'README.txt', 'redistribution_permission': 'unverified'},
        }
        with open(temporary / 'manifest.json', 'x', encoding='utf-8', opener=_private_file) as stream:
            stream.write(json.dumps(metadata, ensure_ascii=False, indent=2) + '\n')
        temporary.rename(target)
    finally:
        if temporary.exists():
            shutil.rmtree(temporary)
    return metadata


def _private_file(path, flags):
    return os.open(path, flags, 0o600)


def verify(root):
    reference = Path(root).expanduser()
    if reference.is_symlink() or not reference.is_dir():
        raise ValueError('Expected a local private reference directory')
    reference = reference.resolve(strict=True)

    def read(name, limit):
        path = reference / name
        if not path.resolve(strict=True).is_relative_to(reference) or not path.is_file():
            raise ValueError(f'Invalid private reference path: {name}')
        return _read(path, limit)

    originals = _originals(read(ZIP_NAME, ZIP_LIMIT))
    for name, expected in originals.items():
        if read(name, len(expected)) != expected:
            raise ValueError(f'Original ASCII file differs from creator ZIP: {name}')
    return originals


def reference_routes(root):
    """Return token-relative GET routes as {path: (content_type, bytes)}."""
    originals = verify(root)
    web = Path(__file__).with_name('three_d_web')
    return {
        'reference-stage/index.html': (HTML, (web / 'reference-stage.html').read_bytes()),
        'reference-stage/stage.js': (JS, (web / 'reference-stage.js').read_bytes()),
        'reference/chiikawa/index.html': (HTML, originals['chiikawa/index.html']),
        'reference/chiikawa/drawing.js': (JS, originals['chiikawa/drawing.js']),
        'reference/chiikawa/chiikawa.js': (JS, originals['chiikawa/chiikawa.js']),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', required=True, type=Path, help='Directory containing the ZIP and character folders')
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--zip', type=Path, help='Local official ZIP')
    source.add_argument('--download', action='store_true', help='Download the reviewed creator archive')
    source.add_argument('--verify', action='store_true', help='Check installed bytes')
    args = parser.parse_args(argv)
    try:
        if args.verify:
            result = {name: digest(data) for name, data in verify(args.root).items()}
        else:
            if args.download:
                with urlopen(ZIP_URL, timeout=20) as response:
                    archive = response.read(ZIP_LIMIT + 1)
            else:
                archive = _read(args.zip, ZIP_LIMIT)
            result = install(args.root, archive)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
