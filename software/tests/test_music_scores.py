"""Full-length score and nonblocking buzzer timeline contract."""
import unittest
from threading import Lock
from unittest.mock import Mock

from pocket_pi.web.hardware.music import PRESETS, parse_melody, parse_score, pitch_frequency
from pocket_pi.web.hardware.outputs import Outputs


class ScoreTests(unittest.TestCase):
    def test_full_score_preserves_order_repeats_and_rests(self):
        phrase = [[64, 250], [0, 100], [64, 250], [67, 400]]
        notes = phrase * 180
        title, result = parse_score({"title": "  연습곡  ", "notes": notes})
        self.assertEqual("연습곡", title)
        self.assertEqual(notes, [list(note) for note in result])
        self.assertEqual(180_000, sum(duration for _, duration in result))
        with self.assertRaises(ValueError):
            parse_melody({"notes": notes})

    def test_rejects_invalid_or_unbounded_scores(self):
        for data in (
            {"title": "", "notes": [[64, 250]]},
            {"title": "invalid\x00title", "notes": [[64, 250]]},
            {"title": "name", "notes": [[True, 250]]},
            {"title": "name", "notes": [[47, 250]]},
            {"title": "name", "notes": [[64, 39]]},
            {"title": "name", "notes": [[0, 250]]},
            {"title": "name", "notes": [[64, 10_001]]},
            {"title": "name", "notes": [[64, 10_000]] * 61},
            {"title": "name", "notes": [[64, 40]] * 4097},
        ):
            with self.subTest(case=str(data)[:65]), self.assertRaises(ValueError):
                parse_score(data)

    def test_original_demo_is_playable_score(self):
        title, notes = PRESETS["mini-stage-demo"]
        self.assertEqual((title, list(notes)), parse_score({"title": title, "notes": [list(n) for n in notes]}))

    def test_late_worker_tick_does_not_stretch_song(self):
        audio_lock = Lock()
        out = Outputs(audio_lock)
        live, buzzer = Mock(), Mock()
        live.output.side_effect = lambda name: [buzzer] if name == "buzzer" else None
        self.assertTrue(out.music(("a", 1), None, [(60, 100), (0, 100), (64, 100)]))
        out.advance(live, 100)
        self.assertEqual(pitch_frequency(60), buzzer.frequency)
        out.advance(live, 100.16)  # Late enough to cross the first tone's release.
        self.assertEqual(0, buzzer.value)
        out.advance(live, 100.21)
        self.assertEqual(pitch_frequency(64), buzzer.frequency)
        out.advance(live, 100.32)
        self.assertIsNone(out.playing)
        buzzer.off.assert_called_once_with()
        self.assertFalse(audio_lock.locked())

    def test_stop_clears_full_score_and_releases_audio(self):
        audio_lock = Lock()
        out = Outputs(audio_lock)
        live, buzzer = Mock(), Mock()
        live.output.side_effect = lambda name: [buzzer] if name == "buzzer" else None
        owner = ("a", 1)
        self.assertTrue(out.music(owner, None, [(64, 250)] * 500))
        out.advance(live, 100)
        self.assertTrue(audio_lock.locked())
        out.cancel(owner)
        out.advance(live, 100.01)
        self.assertIsNone(out.playing)
        self.assertFalse(audio_lock.locked())
        buzzer.off.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
