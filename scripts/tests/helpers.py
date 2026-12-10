"""Shared helpers: throwaway git repositories and script runners (stdlib only)."""
import json
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(SCRIPTS))

GIT = ["git", "-c", "user.name=Test", "-c", "user.email=test@example.com", "-c", "commit.gpgsign=false",
       "-c", "tag.gpgsign=false"]


def git(repo, *args):
    return subprocess.run(GIT + list(args), cwd=repo, check=True, capture_output=True, text=True).stdout.strip()


def make_repo(version="0.1.0"):
    """Create a temp repo with the project's version files; returns its path (as str)."""
    tmp = tempfile.mkdtemp(prefix="mip-release-")
    git(tmp, "init", "-q", "-b", "main")
    (Path(tmp) / "backend").mkdir()
    (Path(tmp) / "frontend").mkdir()
    (Path(tmp) / "backend" / "pyproject.toml").write_text(
        f'[project]\nname = "mip"\nversion = "{version}"\n', encoding="utf-8")
    (Path(tmp) / "frontend" / "package.json").write_text(
        json.dumps({"name": "mip-frontend", "version": version}, indent=2) + "\n", encoding="utf-8")
    (Path(tmp) / "frontend" / "package-lock.json").write_text(json.dumps(
        {"name": "mip-frontend", "version": version, "lockfileVersion": 3,
         "packages": {"": {"name": "mip-frontend", "version": version}}}, indent=2) + "\n", encoding="utf-8")
    git(tmp, "add", "-A")
    git(tmp, "commit", "-q", "-m", "chore: init")
    return tmp


def commit(repo, message):
    git(repo, "commit", "-q", "--allow-empty", "-m", message)


def tag(repo, name):
    git(repo, "tag", "-a", name, "-m", name)


def run_script(name, *args, cwd=None):
    return subprocess.run([sys.executable, str(SCRIPTS / name), *args], cwd=cwd, capture_output=True, text=True,
                          encoding="utf-8")
