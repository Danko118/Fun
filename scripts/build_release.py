"""Package only committed Fun files and the pinned Fun-Games tree."""
import argparse
import subprocess
import sys
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
LIBRARY = "games/Fun-Games"


def git(repo, *args):
    return subprocess.check_output(["git", *args], cwd=repo)


def snapshot(repo, revision, *paths):
    data = git(repo, "archive", "--format=zip", revision, *paths)
    with ZipFile(BytesIO(data)) as archive:
        return {f.filename: archive.read(f) for f in archive.infolist() if not f.is_dir()}


def build(output):
    head = git(ROOT, "rev-parse", "HEAD").decode().strip()
    pin = git(ROOT, "ls-tree", head, LIBRARY).decode().split()[2]
    if not (ROOT / LIBRARY / ".git").exists():
        raise SystemExit("Run git submodule update --init --recursive first.")
    games = snapshot(ROOT / LIBRARY, pin, "games", "LICENSE")
    games["Fun-Games-LICENSE.txt"] = games.pop("LICENSE")
    standard = {k: v for k, v in games.items() if "/environments/after_dark/" not in k}
    if not any(k.endswith("/game.py") for k in standard) or games == standard:
        raise SystemExit("Expected game modules and separate after_dark packs.")
    core = {k: v for k, v in snapshot(ROOT, head).items()
            if not k.startswith((".git", "games/"))}
    core["games/.gitkeep"] = b""
    index = core["frontend/dist/index.html"]
    # Older commits retain previous Vite entry points alongside the active ones.
    for name in list(core):
        if name.startswith("frontend/dist/assets/index-") and Path(name).name.encode() not in index:
            del core[name]

    output.mkdir(parents=True, exist_ok=True)
    for edition, modules in (("Core", {}), ("Standard", standard), ("Full", games)):
        path = output / f"Fun-{edition}.zip"
        version = f"Fun {head}\n" + (f"Fun-Games {pin}\n" if modules else "")
        files = core | modules | {"BUILD.txt": version.encode()}
        with ZipFile(path, "w") as archive:
            for name, data in sorted(files.items()):
                entry = ZipInfo(name)
                entry.create_system = 3
                entry.external_attr = (0o100755 if name == "start.sh" else 0o100644) << 16
                archive.writestr(entry, data, compress_type=ZIP_DEFLATED)
        with TemporaryDirectory() as temp, ZipFile(path) as archive:
            archive.extractall(temp)
            subprocess.run([sys.executable, "-B", "-m", "app", "validate"], cwd=temp, check=True)
        print(f"Verified {path}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=ROOT / "release")
    build(parser.parse_args().output)
