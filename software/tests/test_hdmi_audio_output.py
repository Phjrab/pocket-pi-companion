import tempfile
import unittest
from pathlib import Path

from pocket_pi.voice import VoiceError, playback_device


class HDMIOutputTests(unittest.TestCase):
    def test_rechecks_hotplugged_audio_port_and_keeps_explicit_device(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for index in (0, 1):
                card = root / f'card{index}'
                card.mkdir()
                (card / 'id').write_text(f'vc4hdmi{index}\n')
                (card / 'eld#0').write_text('monitor_name MPI107\nsad_count 0\n')
            with self.assertRaises(VoiceError):
                playback_device('auto-hdmi', root)
            (root / 'card0/eld#0').write_text('monitor_name TV\nsad_count 1\n')
            self.assertEqual(playback_device('auto-hdmi', root), 'default:CARD=vc4hdmi0')
            self.assertEqual(playback_device('hw:2', root), 'hw:2')
