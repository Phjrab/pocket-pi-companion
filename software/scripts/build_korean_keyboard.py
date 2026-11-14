#!/usr/bin/env python3
"""Build opt-in Korean/English layouts from installed Squeekboard templates.

Does not activate layouts or change the session. Generated layouts retain the
installed templates' license (GPL-3+ on the tested Raspberry Pi OS package).
The output directory must not already exist, preserving existing user layouts.
"""
import argparse
from pathlib import Path


def with_toggle(template, wide):
    original = '241.92' if wide else '142.63'
    replacement = '188.16' if wide else '89.145'
    if 'preferences space' not in template or f'width: {original}' not in template:
        raise ValueError('Unsupported Squeekboard template; inspect before adapting')
    return (template.replace('preferences space', 'preferences Hangul space')
            .replace(f'width: {original}', f'width: {replacement}')
            + '\n    Hangul:\n        label: "한/영"\n'
              '        keysym: "F12"\n        outline: "special-2"\n')


def build(source, output):
    layouts = {}
    for name, wide in [('us', False), ('us_wide', True)]:
        layouts[name + '.yaml'] = with_toggle((source / (name + '.yaml')).read_text(), wide)
    korean = layouts['us_wide.yaml']
    shifted = dict(zip('QWERTOP', 'ㅃㅉㄸㄲㅆㅒㅖ'))
    for key, label in zip('qwertyuiopasdfghjklzxcvbnm', 'ㅂㅈㄷㄱㅅㅛㅕㅑㅐㅔㅁㄴㅇㄹㅎㅗㅓㅏㅣㅋㅌㅊㅍㅠㅜㅡ'):
        for symbol, text in [(key, label), (key.upper(), shifted.get(key.upper(), label))]:
            korean += f'    {symbol}:\n        label: "{text}"\n        keysym: "{symbol}"\n'
    layouts.update({'kr.yaml': korean, 'kr_wide.yaml': korean})
    output.mkdir(parents=True, exist_ok=False)
    for name, content in layouts.items():
        (output / name).write_text('# Pocket Pi labels/toggle; derived from the installed Squeekboard layout.\n' + content)
    for item in source.iterdir():
        if item.name not in layouts:
            (output / item.name).symlink_to(item.resolve(), target_is_directory=item.is_dir())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    build(args.source, args.output)


if __name__ == '__main__':
    main()
