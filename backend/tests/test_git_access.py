"""Reading private repositories from a container: a token that goes nowhere but into git, and a list of allowed repositories."""

import base64
import subprocess
from dataclasses import replace
from pathlib import Path

import pytest

from mip.services import scanner

API = "/api/v1"
# An obvious stand-in: no prefix of a real token, no random characters (a secret scanner reads those as a secret).
TOKEN = "fake-token-used-only-in-this-test"
BASIC = base64.b64encode(f"x-access-token:{TOKEN}".encode()).decode()


@pytest.fixture
def with_token(monkeypatch):
    monkeypatch.setattr(scanner, "settings", replace(scanner.settings, git_token=TOKEN))


# --------------------------------------------------------------------------- the token

def test_without_a_token_git_gets_no_credentials(monkeypatch):
    monkeypatch.delenv("GIT_CONFIG_COUNT", raising=False)
    env = scanner.git_environment()
    assert env["GIT_TERMINAL_PROMPT"] == "0"
    assert not [k for k in env if k.startswith("GIT_CONFIG_")]


def test_the_token_goes_to_git_as_a_header_for_one_host(with_token, monkeypatch):
    monkeypatch.delenv("GIT_CONFIG_COUNT", raising=False)
    env = scanner.git_environment()
    assert env["GIT_CONFIG_COUNT"] == "1"
    assert env["GIT_CONFIG_KEY_0"] == "http.https://github.com/.extraheader"
    assert env["GIT_CONFIG_VALUE_0"] == f"AUTHORIZATION: basic {BASIC}"


def test_what_the_operator_has_configured_is_kept(with_token, monkeypatch):
    monkeypatch.setenv("GIT_CONFIG_COUNT", "1")
    monkeypatch.setenv("GIT_CONFIG_KEY_0", "http.sslVerify")
    monkeypatch.setenv("GIT_CONFIG_VALUE_0", "true")
    env = scanner.git_environment()
    assert (env["GIT_CONFIG_COUNT"], env["GIT_CONFIG_KEY_0"], env["GIT_CONFIG_VALUE_0"]) == ("2", "http.sslVerify", "true")
    assert env["GIT_CONFIG_KEY_1"].endswith(".extraheader")


def test_real_git_sends_the_header_to_the_token_host_only(with_token, monkeypatch):
    """Not a fake: ask git itself which header it would send to which URL."""
    monkeypatch.delenv("GIT_CONFIG_COUNT", raising=False)
    env = scanner.git_environment()

    def header_for(url: str) -> str:
        proc = subprocess.run(["git", "config", "--get-urlmatch", "http.extraheader", url], env=env, capture_output=True, text=True)
        return proc.stdout.strip()

    assert header_for("https://github.com/circlek-global/some-repo.git") == f"AUTHORIZATION: basic {BASIC}"
    assert header_for("https://evil.example.com/circlek-global/some-repo.git") == ""
    assert header_for("https://github.com.evil.example.com/o/r.git") == ""


def test_the_token_is_not_in_the_command_line_the_url_or_the_clone(with_token, tmp_path, monkeypatch):
    monkeypatch.setattr(scanner, "settings", replace(scanner.settings, workdir=tmp_path))
    seen = {}

    def fake_run(cmd, **kwargs):
        seen.setdefault("commands", []).append(cmd)
        seen["env"] = kwargs["env"]
        if cmd[1] == "clone":
            Path(cmd[-1]).mkdir(parents=True)
        return subprocess.CompletedProcess(cmd, 0, stdout="abc123\n", stderr="")

    monkeypatch.setattr(scanner.subprocess, "run", fake_run)
    scanner.checkout("r1", "https://github.com/o/r.git", None)
    assert seen["commands"][0][:2] == ["git", "clone"]
    assert all(TOKEN not in part and BASIC not in part for cmd in seen["commands"] for part in cmd)
    assert BASIC in seen["env"]["GIT_CONFIG_VALUE_0"]  # only in the environment of the git process


def test_an_error_message_does_not_carry_the_token(with_token, monkeypatch):
    def failing(cmd, **kwargs):
        return subprocess.CompletedProcess(cmd, 128, stdout="", stderr=f"fatal: unable to access (header AUTHORIZATION: basic {BASIC}) token {TOKEN}")

    monkeypatch.setattr(scanner.subprocess, "run", failing)
    with pytest.raises(scanner.ScanError) as exc:
        scanner._git(["clone", "https://github.com/o/r.git", "x"])
    assert TOKEN not in str(exc.value) and BASIC not in str(exc.value)
    assert "***" in str(exc.value)


def test_the_token_is_not_in_the_representation_of_the_settings(with_token):
    assert TOKEN not in repr(scanner.settings)


# --------------------------------------------------------------------------- the allowed repositories

@pytest.mark.parametrize("url", [
    "https://github.com/circlek-global/evnm-service-migration-intelligence.git",
    "https://github.com/circlek-global/some-repo",
    "https://GitHub.com/CircleK-Global/Some-Repo.git/",
    "git@github.com:circlek-global/some-repo.git",
    "ssh://git@github.com/circlek-global/some-repo.git",
])
def test_a_repository_of_the_allowed_organisation_passes(url, monkeypatch):
    monkeypatch.setattr(scanner, "settings", replace(scanner.settings, allowed_repo_hosts=("github.com/circlek-global",)))
    scanner.check_repository_allowed(url)


@pytest.mark.parametrize("url", [
    "https://github.com/someone-else/repo.git",
    "https://github.com/circlek-global-evil/repo.git",   # the same start, another organisation
    "https://github.com.evil.example.com/circlek-global/repo.git",
    "https://evil.example.com/circlek-global/repo.git",
    "git@gitlab.com:circlek-global/repo.git",
    "https://github.com/",
])
def test_anything_else_is_refused(url, monkeypatch):
    monkeypatch.setattr(scanner, "settings", replace(scanner.settings, allowed_repo_hosts=("github.com/circlek-global",)))
    with pytest.raises(scanner.RepositoryNotAllowed, match="not allowed"):
        scanner.check_repository_allowed(url)


def test_a_whole_host_can_be_allowed(monkeypatch):
    monkeypatch.setattr(scanner, "settings", replace(scanner.settings, allowed_repo_hosts=("github.com",)))
    scanner.check_repository_allowed("https://github.com/anyone/anything.git")
    with pytest.raises(scanner.RepositoryNotAllowed):
        scanner.check_repository_allowed("https://gitlab.com/anyone/anything.git")


def test_with_no_list_every_repository_is_allowed():
    assert scanner.settings.allowed_repo_hosts == ()
    scanner.check_repository_allowed("https://anywhere.example.com/x/y.git")


def test_the_list_does_not_concern_local_paths(monkeypatch):
    monkeypatch.setattr(scanner, "settings", replace(scanner.settings, allowed_repo_hosts=("github.com/circlek-global",)))
    scanner.check_repository_allowed("samples/app-b/frontend")  # local paths have their own switch


def test_the_list_is_read_from_the_environment():
    from mip.config import Settings

    import os

    old = os.environ.get("MIP_ALLOWED_REPO_HOSTS")
    os.environ["MIP_ALLOWED_REPO_HOSTS"] = " GitHub.com/CircleK-Global/ , gitlab.com "
    try:
        assert Settings().allowed_repo_hosts == ("github.com/circlek-global", "gitlab.com")
    finally:
        if old is None:
            del os.environ["MIP_ALLOWED_REPO_HOSTS"]
        else:
            os.environ["MIP_ALLOWED_REPO_HOSTS"] = old


def test_a_repository_that_is_not_allowed_cannot_be_registered(client, demo, monkeypatch):
    from mip.api import projects as projects_api

    monkeypatch.setattr(projects_api.scanner, "settings", replace(scanner.settings, allowed_repo_hosts=("github.com/circlek-global",)))
    app_id = demo["source"]["id"]
    refused = client.post(f"{API}/applications/{app_id}/repositories", json={"name": "x", "provider_url": "https://github.com/other/x.git"})
    assert refused.status_code == 422
    assert refused.json()["error"]["code"] == "repository_not_allowed"
    ok = client.post(f"{API}/applications/{app_id}/repositories", json={"name": "y", "provider_url": "https://github.com/circlek-global/y.git"})
    assert ok.status_code == 201
    client.delete(f"{API}/repositories/{ok.json()['id']}")


def test_a_repository_registered_before_the_list_is_not_cloned(monkeypatch, tmp_path):
    monkeypatch.setattr(scanner, "settings", replace(scanner.settings, allowed_repo_hosts=("github.com/circlek-global",), workdir=tmp_path))
    monkeypatch.setattr(scanner, "_git", lambda *a, **k: pytest.fail("git must not be called"))
    with pytest.raises(scanner.ScanError, match="not allowed"):
        scanner.checkout("r1", "https://github.com/other/x.git", None)
