import importlib.util
import logging
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from fastapi import HTTPException
from pydantic import ValidationError

from .game_api import EnvironmentManifest, GameData
from .models import GameManifest, StartGameRequest

log = logging.getLogger(__name__)


@dataclass
class GamePlugin:
    game_id: str
    manifest: dict[str, Any]
    game_class: type
    environments: dict[str, tuple[EnvironmentManifest, GameData]] = field(default_factory=dict)

    files: dict[str, Path] = field(default_factory=dict)
    rules: str = ""

    def load_files(self, folder):
        # Expose only explicitly public files, never the whole game directory.
        for section, allowed in (
            ("frontend", {".js", ".css"}),
            ("assets", {".png", ".jpg", ".jpeg", ".webp", ".svg", ".gif", ".woff2"}),
        ):
            root = folder / section
            if not root.is_dir() or root.is_symlink() or root.resolve().parent != folder.resolve():
                continue
            for path in root.rglob("*"):
                parts = path.relative_to(root).parts
                if (path.suffix.lower() not in allowed or path.is_symlink() or not path.is_file()
                        or not path.resolve().is_relative_to(root.resolve())
                        or not all(re.fullmatch(r"[a-zA-Z0-9_-][a-zA-Z0-9_.-]*", part) for part in parts)):
                    continue
                self.files[path.relative_to(folder).as_posix()] = path

        if self.manifest["frontend_api_version"] and "frontend/index.js" not in self.files:
            raise ValueError("Missing frontend/index.js")
        rules = folder / "rules.md"
        if rules.is_file() and not rules.is_symlink():
            self.rules = rules.read_text(encoding="utf-8-sig")

    def public_manifest(self):
        data = {key: value for key, value in self.manifest.items() if key != "rules"}
        data["has_styles"] = "frontend/style.css" in self.files
        data["has_rules"] = bool(self.rules.strip())
        return data

    @property
    def settings_model(self):
        return getattr(self.game_class, "Settings", GameData) if self.manifest.get("api_version") else GameData

    def load_contract(self, folder):
        version = self.manifest["environment_format"]
        default = self.manifest["default_environment"]
        if self.manifest["api_version"]:
            if self.manifest.get("kind") != "tool" and not callable(getattr(self.game_class, "get_results", None)):
                raise ValueError("Missing get_results")
            if not issubclass(self.settings_model, GameData):
                raise TypeError("Invalid Settings")
            self.settings_model.model_json_schema()
        if version is None and default is None:
            return
        if not self.manifest["api_version"] or not version or not default:
            raise ValueError("Incomplete environment declaration")
        schema = self.game_class.Environment
        if not issubclass(schema, GameData):
            raise TypeError("Invalid Environment")
        for path in sorted((folder / "environments").iterdir()):
            if not path.is_dir():
                continue
            try:
                meta = EnvironmentManifest.model_validate_json((path / "manifest.json").read_bytes())
                if (meta.id, meta.game_id, meta.format_version) != (path.name, self.game_id, version):
                    raise ValueError("Incompatible environment")
                data = schema.model_validate_json((path / "data.json").read_bytes())
                self.environments[meta.id] = (meta, data)
            except Exception as exc:
                log.warning("Skipping environment %s/%s (%s)", self.game_id, path.name, type(exc).__name__)
        if default not in self.environments:
            raise ValueError("Missing valid default environment")

    def options(self):
        return {
            "settings_schema": self.settings_model.model_json_schema(),
            "default_environment": self.manifest.get("default_environment"),
            "environments": [meta.model_dump() for meta, _ in self.environments.values()],
        }

    def configure(self, body: StartGameRequest):
        key = body.environment_id or self.manifest.get("default_environment")
        if key is not None and key not in self.environments:
            raise HTTPException(422, "Unknown environment")
        try:
            settings = self.settings_model.model_validate(body.settings)
        except ValidationError as exc:
            fields = [".".join(map(str, error["loc"])) for error in exc.errors()]
            raise HTTPException(422, {"message": "Invalid settings", "fields": fields}) from None
        return key, settings, self.environments[key][1] if key else None


class GameRegistry:
    def __init__(self, games_dir: Path):
        self.games_dir = games_dir
        self.plugins: dict[str, GamePlugin] = {}

    def module_folders(self) -> list[Path]:
        # Resolve local overrides before importing any module.
        library = self.games_dir / "Fun-Games"
        folders = {}
        for base in (library / "games", self.games_dir):
            if not base.is_dir():
                continue
            for folder in base.iterdir():
                if folder == library or folder.name.startswith((".", "__")):
                    continue
                if folder.is_dir():
                    folders[folder.name] = folder
        return sorted(folders.values(), key=lambda path: path.name)

    def load_all(self):
        self.games_dir.mkdir(parents=True, exist_ok=True)
        self.plugins.clear()
        for folder in self.module_folders():
            manifest_path = folder / "manifest.json"
            module_path = folder / "game.py"
            if not manifest_path.exists() or not module_path.exists():
                continue
            try:
                manifest = GameManifest.model_validate_json(manifest_path.read_bytes()).model_dump()
                game_id = manifest["id"]
                if game_id != folder.name:
                    raise ValueError("manifest id must match directory name")
                spec = importlib.util.spec_from_file_location(f"fun_game_{game_id}", module_path)
                if spec is None or spec.loader is None:
                    raise RuntimeError("Unable to load game module")
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)
                game_class = getattr(module, "Game")
                methods = ('start', 'handle_action', 'public_state', 'private_state', 'stop')
                if not isinstance(game_class, type) or not all(callable(getattr(game_class, m, None)) for m in methods):
                    raise ValueError('Invalid Game interface')
                if hasattr(game_class, "on_player_event") and not callable(game_class.on_player_event):
                    raise ValueError("Invalid on_player_event")
                plugin = GamePlugin(game_id, manifest, game_class)
                plugin.load_contract(folder)
                plugin.load_files(folder)
                self.plugins[game_id] = plugin
            except Exception as exc:
                log.warning("Skipping %s (%s)", folder.name, type(exc).__name__)

    def list_games(self):
        return [plugin.public_manifest() for plugin in self.plugins.values()]

    def get(self, game_id: str) -> GamePlugin:
        if game_id not in self.plugins:
            raise HTTPException(status_code=404, detail="Game not found")
        return self.plugins[game_id]
