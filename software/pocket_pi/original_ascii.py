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
PAGE_ROOT = 'https://miya-prompts.pages.dev/ascii/'
ZIP_NAME = 'ascii-meokjakgwi-code.zip'
ZIP_SHA256 = 'fa2c7ace7fdfc8a1847dfca605a9ff921c4ad04bf343961c49619750394d1809'
HTML_SHA256_BY_CHARACTER = {
    'chiikawa': '3b915a52de44358b72386b40adc281f95c15f9841336f4732df788338491a357',
    'hachiware': '575baa94cd9c9f356df568d49c3d3ad4c558c09a5c030f0f06b933510812bbaa',
    'usagi': '9a4cb077b4f5ff98209b6bb3827e34e021fc40a659094ac5c9819d03dd0116ce',
}
CHARACTERS = tuple(HTML_SHA256_BY_CHARACTER)
HTML_SHA256 = HTML_SHA256_BY_CHARACTER['chiikawa']
ZIP_LIMIT = 1024 * 1024


def _selection(character):
    if character is None:
        return CHARACTERS
    if character not in CHARACTERS:
        raise ValueError(f'Unsupported original ASCII character: {character}')
    return (character,)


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


def _originals(archive, character):
    if len(archive) > ZIP_LIMIT or digest(archive) != ZIP_SHA256:
        raise ValueError('Creator ZIP SHA-256 does not match the reviewed archive')
    # The digest is checked before ZIP decoding. Read only the explicit members.
    selected = _selection(character)
    names = ['README.txt']
    for name in selected:
        names.extend(f'{name}/{member}' for member in ('index.html', 'drawing.js',
                     f'{name}.js', 'template.html', 'build.mjs'))
    with ZipFile(BytesIO(archive)) as zip_file:
        originals = {name: zip_file.read(name) for name in names}
    for name in selected:
        if digest(originals[f'{name}/index.html']) != HTML_SHA256_BY_CHARACTER[name]:
            raise ValueError(f'Creator {name} HTML does not match the reviewed page')
    return originals


def install(root, archive, character=None):
    """Install a new private release; existing directories are kept intact."""
    originals = _originals(archive, character)
    selected = _selection(character)
    target = Path(root).expanduser()
    target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if target.exists() or target.is_symlink():
        raise FileExistsError(f'Original ASCII directory already exists: {target}')
    temporary = Path(tempfile.mkdtemp(prefix='.reference-', dir=target.parent))
    try:
        for name in selected:
            (temporary / name).mkdir(mode=0o700)
        files = {ZIP_NAME: archive, **originals}
        for name, data in files.items():
            with open(temporary / name, 'xb', opener=_private_file) as stream:
                stream.write(data)
        metadata = {
            'creator': 'miya__dev',
            'source': {'archive': ZIP_URL, 'download_page': INDEX_URL,
                       'public_pages': {name: f'{PAGE_ROOT}{name}.html' for name in selected}},
            'files_sha256': {name: digest(data) for name, data in files.items()},
            'enabled_characters': list(selected),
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


def verify(root, character=None):
    reference = Path(root).expanduser()
    if reference.is_symlink() or not reference.is_dir():
        raise ValueError('Expected a local private reference directory')
    reference = reference.resolve(strict=True)

    def read(name, limit):
        path = reference / name
        if not path.resolve(strict=True).is_relative_to(reference) or not path.is_file():
            raise ValueError(f'Invalid private reference path: {name}')
        return _read(path, limit)

    originals = _originals(read(ZIP_NAME, ZIP_LIMIT), character)
    for name, expected in originals.items():
        if read(name, len(expected)) != expected:
            raise ValueError(f'Original ASCII file differs from creator ZIP: {name}')
    return originals


def reference_routes(root, character='chiikawa'):
    """Return the verified GET routes for one fixed-character browser host."""
    if character not in CHARACTERS:
        raise ValueError(f'Unsupported original ASCII character: {character}')
    originals = verify(root, character=character)
    web = Path(__file__).with_name('three_d_web')
    wrapper = (web / 'reference-stage.html').read_bytes()
    marker = b'data-character="chiikawa"'
    if wrapper.count(marker) != 1:
        raise ValueError('Original ASCII wrapper has an invalid character marker')
    wrapper = wrapper.replace(marker, f'data-character="{character}"'.encode('ascii'), 1)
    source = f'{character}/index.html'
    return {
        'reference-stage/index.html': (HTML, wrapper),
        'reference-stage/stage.js': (JS, (web / 'reference-stage.js').read_bytes()),
        f'reference/{source}': (HTML, originals[source]),
        **{f'reference/{character}/{member}': (JS, originals[f'{character}/{member}'])
           for member in ('drawing.js', f'{character}.js')},
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', required=True, type=Path, help='Directory containing the ZIP and character folders')
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--zip', type=Path, help='Local official ZIP')
    source.add_argument('--download', action='store_true', help='Download the reviewed creator archive')
    source.add_argument('--verify', action='store_true', help='Check installed bytes')
    parser.add_argument('--character', choices=CHARACTERS, help='Limit install or verification to one character')
    args = parser.parse_args(argv)
    try:
        if args.verify:
            result = {name: digest(data) for name, data in verify(args.root, character=args.character).items()}
        else:
            if args.download:
                with urlopen(ZIP_URL, timeout=20) as response:
                    archive = response.read(ZIP_LIMIT + 1)
            else:
                archive = _read(args.zip, ZIP_LIMIT)
            result = install(args.root, archive, character=args.character)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
