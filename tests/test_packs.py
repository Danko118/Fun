import json
import re
import unittest
from pathlib import Path

SRC = Path(__file__).resolve().parents[1] / "frontend" / "src"


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


class TestPacks(unittest.TestCase):
    def test_metadata(self):
        for folder in ("themes", "locales"):
            for path in (SRC / folder).glob("*.json"):
                with self.subTest(path=path):
                    data = read(path)
                    self.assertEqual(data["version"], 1)
                    self.assertEqual(data["id"], path.stem)
                    self.assertRegex(path.stem, r"^[a-z][a-z0-9-]*$")
                    for key in ("name", "author"):
                        self.assertIsInstance(data[key], str)
                        self.assertTrue(data[key].strip())

    def test_translations(self):
        def check(source, target, key):
            if isinstance(source, dict):
                self.assertEqual(set(source), set(target), key)
                for k, value in source.items():
                    check(value, target[k], f"{key}.{k}")
            else:
                self.assertTrue(target.strip(), key)
                self.assertCountEqual(re.findall(r"\{\w+\}", source),
                                      re.findall(r"\{\w+\}", target), key)

        base = read(SRC / "locales/en.json")
        for path in (SRC / "locales").glob("*.json"):
            pack = read(path)
            for section in ("ui", "network", "save", "games"):
                check(base[section], pack[section], f"{path.stem}.{section}")

    def test_theme_values(self):
        allowed = set("bg surface panel shell line hair text muted accent action glow soft gold green red round button sky shadow".split())
        for path in (SRC / "themes").glob("*.json"):
            tokens = read(path)["tokens"]
            self.assertTrue(set(tokens) <= allowed, path)
            for value in tokens.values():
                self.assertRegex(value, r"^[a-zA-Z0-9 #%.,()-]+$")
                self.assertNotRegex(value.lower(), r"url|image|var\(")
