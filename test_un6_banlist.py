import json
import unittest

from tools.scan_un6 import ROOT, competitive_roster


def read_catalog(name):
    data = json.loads((ROOT / "docs/un6" / name).read_text(encoding="utf-8"))
    return {int(key): value for key, value in data.items()}


class CompetitiveRosterTests(unittest.TestCase):
    def test_transformed_slots_are_blocked_even_if_selectable(self):
        base = read_catalog("personajes.json")
        variants = read_catalog("variantes.json")
        self.assertEqual(set(variants), set(range(47, 57)) | {73, 75})
        roster = competitive_roster({**base, **variants}, {})
        self.assertEqual(roster, read_catalog("competitivo.json"))
        self.assertEqual(len(roster), 84)
        codes = {char["code"] for char in roster.values()}
        for cid, char in variants.items():
            self.assertNotIn(cid, roster)
            self.assertNotIn(char["code"], codes)
        self.assertIn("tyy", codes)

    def test_wrong_code_aborts_export(self):
        variants = read_catalog("variantes.json")
        variants[54]["code"] = "tyy"
        with self.assertRaises(ValueError):
            competitive_roster(read_catalog("personajes.json"), variants)
