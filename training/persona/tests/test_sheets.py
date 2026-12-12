from pathlib import Path
from tempfile import TemporaryDirectory
import sys
import unittest

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from validate_sheets import SHEETS, load_sheet, validate_sheets


class SheetTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path = Path(temporary.name) / "chiikawa.yaml"
        self.sheet = load_sheet(SHEETS / self.path.name)

    def load_changed_sheet(self):
        self.path.write_text(yaml.safe_dump(self.sheet, allow_unicode=True), encoding="utf-8")
        return load_sheet(self.path)

    def test_loads_research_and_reference_sheets(self):
        sheets = validate_sheets()
        self.assertEqual(set(sheets), {"chiikawa", "hachiware", "usagi"})
        self.assertEqual(
            {character for character, sheet in sheets.items() if sheet["training_target"]},
            {"chiikawa", "hachiware"},
        )

    def test_rejects_unknown_source_for_a_claim(self):
        self.sheet["speech"]["original"][0]["sources"] = ["missing"]
        with self.assertRaisesRegex(ValueError, r"chiikawa.yaml: speech\.original\[1\]\.sources"):
            self.load_changed_sheet()

    def test_rejects_one_source_for_agreement_between_sources(self):
        claim = self.sheet["speech"]["original"][0]
        claim["sources"] = ["namuwiki", "namuwiki"]
        with self.assertRaisesRegex(ValueError, "at least two distinct sources"):
            self.load_changed_sheet()

    def test_rejects_blank_and_non_text_forbidden_strings(self):
        for bad in ("", " \t", " 고객님", True):
            with self.subTest(value=bad):
                self.sheet["forbidden"] = [bad]
                with self.assertRaisesRegex(ValueError, "forbidden: expected a non-empty string"):
                    self.load_changed_sheet()

    def test_rejects_example_that_contains_forbidden_string(self):
        self.sheet["examples"][0]["reply"] = "고객님, 안녕."
        with self.assertRaisesRegex(ValueError, r"examples\[1\]\.reply: contains a forbidden string"):
            self.load_changed_sheet()

    def test_requires_training_flag_to_match_the_character(self):
        self.sheet["training_target"] = "true"
        with self.assertRaisesRegex(ValueError, "training_target: expected True"):
            self.load_changed_sheet()

    def test_requires_character_to_match_file_name(self):
        self.sheet["character"] = "hachiware"
        with self.assertRaisesRegex(ValueError, "character: expected a known character"):
            self.load_changed_sheet()
