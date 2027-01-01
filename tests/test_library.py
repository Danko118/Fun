import shutil
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from app.games import GameRegistry


class LibraryTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.registry = GameRegistry(self.root)
        self.library = self.root / "Fun-Games"
        self.library.mkdir()

    def test_uninitialized_submodule_is_empty(self):
        self.registry.load_all()
        self.assertEqual(self.registry.module_folders(), [])
        self.assertEqual(self.registry.list_games(), [])

    def test_local_override_and_fallback(self):
        examples = Path(__file__).resolve().parents[1] / "examples"
        bundled = self.library / "games" / "dice"
        shutil.copytree(examples / "dice", bundled)
        shutil.copytree(examples / "quiz", self.root / "quiz")
        local = self.root / "dice"
        shutil.copytree(bundled, local)
        self.registry.load_all()
        self.assertEqual(set(self.registry.plugins), {"dice", "quiz"})
        self.assertEqual(self.registry.module_folders(), [local, self.root / "quiz"])
        shutil.rmtree(local)
        self.registry.load_all()
        self.assertEqual(self.registry.module_folders(), [bundled, self.root / "quiz"])
        self.assertIn("dice", self.registry.plugins)
