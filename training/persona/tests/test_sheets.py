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

    def select_usagi(self):
        self.path = self.path.with_name("usagi.yaml")
        self.sheet = load_sheet(SHEETS / self.path.name)

    def load_changed_sheet(self):
        self.path.write_text(yaml.safe_dump(self.sheet, allow_unicode=True), encoding="utf-8")
        return load_sheet(self.path)

    def test_loads_all_three_training_sheets(self):
        sheets = validate_sheets()
        self.assertEqual(set(sheets), {"chiikawa", "hachiware", "usagi"})
        self.assertEqual(
            {character for character, sheet in sheets.items() if sheet["training_target"]},
            {"chiikawa", "hachiware", "usagi"},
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

    def test_requires_legacy_calls_to_remain_enabled(self):
        self.select_usagi()
        for call in self.sheet["calls"]:
            if call["form"] == "우나":
                call["enabled"] = False
        with self.assertRaisesRegex(ValueError, "required calls must be enabled: 우나"):
            self.load_changed_sheet()

    def test_requires_at_least_five_researched_calls(self):
        self.select_usagi()
        legacy = {"우나", "우라", "야하", "푸르르르"}
        self.sheet["calls"] = [call for call in self.sheet["calls"] if call["form"] in legacy]
        with self.assertRaisesRegex(ValueError, "document at least five distinct calls"):
            self.load_changed_sheet()

    def test_rejects_combined_or_punctuated_forms(self):
        self.select_usagi()
        for value in ("야하 우라", "우나!"):
            with self.subTest(form=value):
                self.sheet["calls"][0]["form"] = value
                with self.assertRaisesRegex(ValueError, "expected one unpunctuated Hangul call"):
                    self.load_changed_sheet()

    def test_rejects_duplicate_forms(self):
        self.select_usagi()
        self.sheet["calls"].append(self.sheet["calls"][0].copy())
        with self.assertRaisesRegex(ValueError, "duplicate call"):
            self.load_changed_sheet()

    def test_requires_boolean_for_call_status(self):
        self.select_usagi()
        self.sheet["calls"][0]["enabled"] = "true"
        with self.assertRaisesRegex(ValueError, r"calls\[1\]\.enabled: expected a boolean"):
            self.load_changed_sheet()
