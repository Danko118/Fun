"""First-run installer. Only the standard library is needed here."""
import os
import subprocess
import sys
from pathlib import Path


def main():
    if sys.version_info < (3, 11):
        sys.exit("Fun requires Python 3.11 or newer.")
    os.chdir(Path(__file__).resolve().parent)
    env = Path(".venv")
    python = env / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if not python.is_file():
        print("Creating .venv ...", flush=True)
        subprocess.run([sys.executable, "-m", "venv", str(env)], check=True)
    marker = env / ".fun-requirements"
    requirements = Path("requirements.txt").read_bytes()
    if not marker.exists() or marker.read_bytes() != requirements:
        print("Installing Fun dependencies ...", flush=True)
        subprocess.run([str(python), "-m", "pip", "install", "-r", "requirements.txt"], check=True)
        marker.write_bytes(requirements)
    args = [str(python), "-m", "app", *sys.argv[1:]]
    if os.name == "nt":
        sys.exit(subprocess.call(args))
    os.execv(args[0], args)


if __name__ == "__main__":
    try:
        main()
    except subprocess.CalledProcessError as exc:
        sys.exit(exc.returncode)
    except KeyboardInterrupt:
        pass
