"""Cloning a remote repository again must work on every OS (it used to call an external `rm`)."""

import os
import stat
from dataclasses import replace
from pathlib import Path

import pytest

from mip.services import scanner


def _write_like_git(root: Path) -> Path:
    """A tree as `git clone` leaves it: pack files are read-only, which Windows refuses to delete."""
    pack_dir = root / ".git" / "objects" / "pack"
    pack_dir.mkdir(parents=True)
    pack = pack_dir / "pack-1.pack"
    pack.write_text("x")
    os.chmod(pack, stat.S_IREAD)
    (root / "src").mkdir()
    (root / "src" / "app.py").write_text("print('hi')")
    return pack


def test_remove_tree_deletes_read_only_files(tmp_path):
    clone = tmp_path / "clone"
    _write_like_git(clone)
    scanner.remove_tree(clone)
    assert not clone.exists()


def test_remove_tree_reports_a_failure_as_scan_error(tmp_path, monkeypatch):
    clone = tmp_path / "clone"
    _write_like_git(clone)

    def refuse(*_a, **_k):
        raise PermissionError("in use")

    monkeypatch.setattr(scanner.shutil, "rmtree", refuse)
    with pytest.raises(scanner.ScanError, match="Cannot remove the previous clone"):
        scanner.remove_tree(clone)


def test_remote_repository_can_be_cloned_a_second_time(tmp_path, monkeypatch):
    monkeypatch.setattr(scanner, "settings", replace(scanner.settings, workdir=tmp_path))
    clones: list[str] = []

    def fake_git(args, cwd=None, timeout=300):
        if args[0] == "clone":
            dest = Path(args[-1])
            assert not dest.exists(), "the previous clone has to be gone before cloning again"
            _write_like_git(dest)
            clones.append(args[-2])
            return ""
        if args[:2] == ["rev-parse", "HEAD"]:
            return "abc123"
        return "main"

    monkeypatch.setattr(scanner, "_git", fake_git)
    url = "https://example.com/org/repo.git"
    first = scanner.checkout("repo-1", url, None)
    second = scanner.checkout("repo-1", url, None)  # an analysis again, or a rescan after a push
    assert clones == [url, url]
    assert first[1] == second[1] == "abc123"
    assert second[0].is_dir()
