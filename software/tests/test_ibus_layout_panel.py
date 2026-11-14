"""Mode-only mapping does not require GI or touch the user's session."""
import importlib.util
from pathlib import Path
import unittest

spec = importlib.util.spec_from_file_location('ibus_layout_panel', Path(__file__).resolve().parents[1]/'scripts/ibus_layout_panel.py')
panel = importlib.util.module_from_spec(spec)
spec.loader.exec_module(panel)


class LayoutModeTests(unittest.TestCase):
    def test_explicit_hangul_and_latin_states(self):
        self.assertEqual(panel.layout_for_property('InputMode', 1), 'kr')
        self.assertEqual(panel.layout_for_property('InputMode', 0), 'us')

    def test_unrelated_and_inconsistent_properties_do_not_change_layout(self):
        for key, state in [('Other', 0), ('InputMode', 2), ('InputMode', None), ('', 1)]:
            self.assertIsNone(panel.layout_for_property(key, state))
