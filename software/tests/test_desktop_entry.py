import argparse
import importlib.util
import os
from pathlib import Path
import shlex
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

spec = importlib.util.spec_from_file_location('desktop_installer', Path(__file__).resolve().parents[1] / 'scripts/install_desktop_entry.py')
installer = importlib.util.module_from_spec(spec)
spec.loader.exec_module(installer)


class DesktopEntryTests(unittest.TestCase):
    def test_exec_spaces_quotes_percent_and_metacharacters(self):
        original = '/a path/with "quotes"/a$`b%f\\c'
        # Decode Desktop Entry string escaping, then Exec quoting. Percent
        # field codes are expanded only after tokenization by desktop launchers.
        encoded = installer.exec_arg(original)
        decoded = encoded.replace('\\\\', '\\')
        tokens = shlex.split(decoded)
        actual = tokens[0].replace('\\$', '$').replace('\\`', '`').replace('%%', '%')
        self.assertEqual(actual, original)
        self.assertIn('%%f', encoded)

    def test_install_idempotent_and_refuse_unrelated_or_symlink(self):
        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary).resolve()
            desktop = home / '바탕 화면'
            args = argparse.Namespace()
            for key in ('python', 'server', 'model', 'config'):
                path = home / (key + ' with "quote"')
                path.write_text('{}')
                path.chmod(0o700)
                setattr(args, key, path)
            args.assets = home
            args.settings = home / 'settings.json'
            with patch.object(installer.Path, 'home', return_value=home), patch.dict(os.environ, {'XDG_DATA_HOME': str(home / '.local/share')}), patch.object(installer.subprocess, 'check_output', return_value=str(desktop)+'\n'):
                interpreter = args.python
                alias = home / 'venv python'
                alias.symlink_to(interpreter)
                args.python = alias
                targets = installer.install(args)
                self.assertEqual(args.python, alias)
                self.assertIn(desktop / 'pocket-pi-local-chat.desktop', targets)
                self.assertTrue(all(p.stat().st_mode & 0o777 == 0o755 for p in targets))
                content = targets[0].read_text()
                self.assertIn('Terminal=false', content)
                self.assertNotIn('/bin/sh', content)
                default_exec = next(line for line in content.splitlines() if line.startswith('Exec='))
                self.assertTrue(default_exec.startswith('Exec=' + installer.exec_arg(alias) + ' '))
                self.assertNotIn('XMODIFIERS', default_exec)
                args.input_method = 'ibus'
                installer.install(args)
                ibus_exec = next(line for line in targets[0].read_text().splitlines() if line.startswith('Exec='))
                prefix = 'Exec=' + ' '.join(map(installer.exec_arg, ['/usr/bin/env', 'XMODIFIERS=@im=ibus', alias])) + ' '
                self.assertTrue(ibus_exec.startswith(prefix))
                self.assertNotIn('GTK_IM_MODULE', ibus_exec)
                opt_in = ' ' + ' '.join(map(installer.exec_arg, ['--input-method', 'ibus']))
                self.assertEqual(ibus_exec[len(prefix):], default_exec[len('Exec=' + installer.exec_arg(alias) + ' '):] + opt_in)
                args.input_method = None
                ET.fromstring((home / '.local/share/icons/pocket-pi-local-chat.svg').read_text())
                installer.install(args)
                originals = {p: p.read_bytes() for p in targets}
                args.side_by_side = True
                args.settings = home / 'candidate-settings.json'
                candidate = installer.install(args)
                self.assertIn(desktop / 'pocket-pi-local-chat-candidate.desktop', candidate)
                self.assertTrue(set(candidate).isdisjoint(targets))
                for p in candidate:
                    self.assertIn('Name=Pocket Pi (후보)\n', p.read_text())
                    self.assertIn(installer.exec_arg(args.settings), p.read_text())
                self.assertTrue((home / '.local/share/icons/pocket-pi-local-chat-candidate.svg').is_file())
                self.assertEqual(originals, {p: p.read_bytes() for p in targets})
                args.side_by_side = False
                targets[0].write_text('unrelated')
                with self.assertRaises(ValueError):
                    installer.install(args)
                targets[0].unlink()
                targets[0].symlink_to(home / 'other')
                with self.assertRaises(ValueError):
                    installer.install(args)

    def test_private_group_writable_desktop_accepted(self):
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary).resolve()
            desktop = home / 'Desktop'
            desktop.mkdir()
            desktop.chmod(0o775)
            user = SimpleNamespace(pw_uid=os.getuid(), pw_gid=os.getgid(), pw_name='pi')
            group = SimpleNamespace(gr_mem=[])
            with patch.object(installer.pwd, 'getpwuid', return_value=user), patch.object(installer.pwd, 'getpwall', return_value=[user]), patch.object(installer.grp, 'getgrgid', return_value=group):
                self.assertEqual(installer.safe_directory(desktop, home), desktop)
                self.assertEqual(desktop.stat().st_mode & 0o777, 0o775)

    def test_shared_group_writable_desktop_refused(self):
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as temporary:
            home = Path(temporary).resolve()
            desktop = home / 'Desktop'
            desktop.mkdir()
            desktop.chmod(0o775)
            user = SimpleNamespace(pw_uid=os.getuid(), pw_gid=os.getgid(), pw_name='pi')
            other = SimpleNamespace(pw_uid=os.getuid()+1, pw_gid=os.getgid(), pw_name='other')
            with patch.object(installer.pwd, 'getpwuid', return_value=user), patch.object(installer.grp, 'getgrgid', return_value=SimpleNamespace(gr_mem=['other'])), patch.object(installer.pwd, 'getpwall', return_value=[user]):
                with self.assertRaises(ValueError):
                    installer.safe_directory(desktop, home)
            with patch.object(installer.pwd, 'getpwuid', return_value=user), patch.object(installer.grp, 'getgrgid', return_value=SimpleNamespace(gr_mem=[])), patch.object(installer.pwd, 'getpwall', return_value=[user, other]):
                with self.assertRaises(ValueError):
                    installer.safe_directory(desktop, home)
            desktop.chmod(0o777)
            with self.assertRaises(ValueError):
                installer.safe_directory(desktop, home)


if __name__ == '__main__':
    unittest.main()
