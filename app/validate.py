"""Validate trusted local content without opening a network socket."""
import json
import re
from pathlib import Path

from .games import GameRegistry

ROOT = Path(__file__).resolve().parents[1]
TOKENS = set("bg surface panel shell line hair text muted accent action glow soft gold green red round button sky shadow".split())


def read(path):
    return json.loads(path.read_text(encoding="utf-8-sig"))


def strings(base, target, key):
    if isinstance(base, dict):
        if not isinstance(target, dict) or base.keys() != target.keys():
            raise ValueError(f"{key}: translation keys do not match")
        for name, value in base.items():
            strings(value, target[name], f"{key}.{name}")
    elif not isinstance(target, str) or not target.strip():
        raise ValueError(f"{key}: empty translation")
    elif sorted(re.findall(r"\{\w+\}", base)) != sorted(re.findall(r"\{\w+\}", target)):
        raise ValueError(f"{key}: placeholders do not match")


def check_pack(path):
    pack = read(path)
    if (pack["version"] != 1 or type(pack["version"]) is not int or pack["id"] != path.stem
            or path.stem == "auto" or not re.fullmatch(r"[a-z][a-z0-9-]*", path.stem)):
        raise ValueError("Invalid id or version")
    for key in ("author", "name"):
        if not isinstance(pack[key], str) or not pack[key].strip():
            raise ValueError(f"Missing {key}")
    if path.parent.name == "locales":
        base = read(path.parent / "en.json")
        for key in ("ui", "network", "save", "games"):
            strings(base[key], pack[key], key)
        return
    for name, value in pack["tokens"].items():
        if (name not in TOKENS or not re.fullmatch(r"[a-z0-9 #%.,()-]+", value, re.I)
                or re.search(r"url|image|var\(", value, re.I)):
            raise ValueError(f"Invalid theme token {name}")
    if "background" in pack:
        image = pack["background"]
        if image == "night.svg":
            background = path.parent.parent / image
        elif re.fullmatch(r"[^/\\:]+\.(?:png|jpe?g|webp)", image):
            background = path.parent / image
        else:
            raise ValueError("Invalid background path")
        if not background.is_file():
            raise ValueError(f"Missing background {image}")


def validate(root=ROOT):
    errors = []
    games = GameRegistry(root / "games")
    games.load_all()
    folders = [p for p in games.games_dir.iterdir()
               if p.is_dir() and not p.name.startswith((".", "__"))]
    for folder in folders:
        plugin = games.plugins.get(folder.name)
        if plugin is None:
            errors.append(f"{folder.name}: game module failed to load, check manifest.json, game.py and frontend")
            continue
        for path in (folder / "environments").glob("*"):
            if path.is_dir() and path.name not in plugin.environments:
                errors.append(f"{folder.name}/{path.name}: invalid environment")
        print(f"OK game {folder.name}, {len(plugin.environments)} environments")
    if not folders:
        print("No games installed")
    for folder, default in (("locales", "en"), ("themes", "midnight")):
        path = root / "frontend" / "src" / folder
        for file in sorted(set(path.glob("*.json")) | {path / f"{default}.json"}):
            try:
                check_pack(file)
                print(f"OK {folder}/{file.name}")
            except (ValueError, KeyError, TypeError, AttributeError, OSError) as exc:
                errors.append(f"{folder}/{file.name}: {exc}")
    for error in errors:
        print("ERROR", error)
    print(f"Validation complete, {len(errors)} errors")
    return errors
