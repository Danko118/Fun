import json
import shutil
import unittest
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory

from app.validate import ROOT, validate


class ValidationTests(unittest.TestCase):
    def test_packages_and_broken_environment(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            source = root / "frontend/src"
            for folder in ("themes", "locales"):
                shutil.copytree(ROOT / "frontend/src" / folder, source / folder)
            shutil.copy(ROOT / "frontend/src/night.svg", source)
            shutil.copytree(ROOT / "examples/quiz", root / "games/quiz")
            with redirect_stdout(StringIO()):
                self.assertEqual(validate(root), [])
            locale = source / "locales/ru.json"
            data = json.loads(locale.read_text(encoding="utf-8-sig"))
            data["ui"]["fit"] = "Missing placeholder"
            locale.write_text(json.dumps(data), encoding="utf-8")
            (source / "themes/broken.json").write_text("{}", encoding="utf-8")
            (root / "games/quiz/environments/math/data.json").write_text("{}", encoding="utf-8")
            (root / "games/unfinished").mkdir()
            with redirect_stdout(StringIO()):
                errors = validate(root)
            for name in ("locales/ru.json", "themes/broken.json", "quiz/math", "unfinished"):
                self.assertTrue(any(name in e for e in errors), name)
