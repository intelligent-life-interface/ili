"""Tests for jobs/github_project_sync.py.

Covers the cases promised by the module docstring: clone, fast-forward pull,
conflict abort without local change, symlink skip, missing token, non-git folder.

Clone/pull run against a real local git repo (no GitHub access needed) —
_patch_clone_url only swaps the https://github.com/...-URL for the local path;
the rest of the function (ff-only, error paths) runs through real git unchanged.
Note: the ASKPASS script is written and cleaned up, but git never prompts for
a local path, so ASKPASS itself is not exercised here.
"""
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest

# Same bootstrap as jobs/github_project_sync.py itself (no __init__.py in jobs/)
_JOBS_DIR = Path(__file__).resolve().parents[1] / "jobs"
if str(_JOBS_DIR) not in sys.path:
    sys.path.insert(0, str(_JOBS_DIR))

import github_project_sync as gps  # noqa: E402


_GIT_ENV = {
    **os.environ,
    "GIT_AUTHOR_NAME": "Test",
    "GIT_AUTHOR_EMAIL": "test@example.invalid",
    "GIT_COMMITTER_NAME": "Test",
    "GIT_COMMITTER_EMAIL": "test@example.invalid",
}


def _git(args, cwd):
    result = subprocess.run(
        ["git", *args], cwd=cwd, capture_output=True, text=True, env=_GIT_ENV
    )
    assert result.returncode == 0, f"git {args} failed: {result.stderr}"
    return result


@pytest.fixture
def origin_repo(tmp_path):
    """Local git repo standing in for a GitHub remote (no network needed)."""
    origin = tmp_path / "origin.git"
    origin.mkdir()
    _git(["init", "--bare", "-b", "main"], cwd=origin)

    seed = tmp_path / "_seed"
    seed.mkdir()
    _git(["init", "-b", "main"], cwd=seed)
    (seed / "README.md").write_text("initial\n")
    _git(["add", "README.md"], cwd=seed)
    _git(["commit", "-m", "initial"], cwd=seed)
    _git(["remote", "add", "origin", str(origin)], cwd=seed)
    _git(["push", "origin", "main"], cwd=seed)
    return origin


def _patch_clone_url(monkeypatch, local_path):
    """Swaps the hardcoded https://github.com/-URL for a local path.

    Exercises the real git-clone invocation (env setup, timeout, error handling)
    without reaching GitHub.
    """
    real_run = subprocess.run

    def fake_run(cmd, **kwargs):
        cmd = list(cmd)
        if len(cmd) >= 3 and cmd[0] == "git" and cmd[1] == "clone":
            cmd[2] = str(local_path)
        return real_run(cmd, **kwargs)

    monkeypatch.setattr(gps.subprocess, "run", fake_run)


def test_sync_repo_invalid_name(tmp_path):
    result = gps._sync_repo("no-slash", tmp_path / "x")
    assert result["status"] == "skipped"
    assert result["reason"] == "invalid_name"


def test_sync_repo_symlink_skipped(tmp_path):
    real_dir = tmp_path / "real"
    real_dir.mkdir()
    link = tmp_path / "link"
    link.symlink_to(real_dir)

    result = gps._sync_repo("octocat/demo", link)

    assert result["status"] == "skipped"
    assert result["reason"] == "symlink"


def test_sync_repo_not_a_git_repo(tmp_path):
    plain = tmp_path / "plain"
    plain.mkdir()
    (plain / "file.txt").write_text("x")

    result = gps._sync_repo("octocat/demo", plain)

    assert result["status"] == "skipped"
    assert result["reason"] == "not_a_git_repo"


def test_sync_repo_missing_token_does_not_attempt_clone(tmp_path, monkeypatch):
    monkeypatch.delenv("ILI_GITHUB_TOKEN", raising=False)
    target = tmp_path / "missing_token_target"

    result = gps._sync_repo("octocat/demo", target)

    assert result["status"] == "error"
    assert "ILI_GITHUB_TOKEN" in result["reason"]
    assert not target.exists()


def test_sync_repo_clone_success(tmp_path, monkeypatch, origin_repo):
    monkeypatch.setenv("ILI_GITHUB_TOKEN", "dummy-token")
    _patch_clone_url(monkeypatch, origin_repo)
    target = tmp_path / "clone_target"

    result = gps._sync_repo("octocat/demo", target)

    assert result["status"] == "cloned"
    assert (target / ".git").exists()
    assert (target / "README.md").read_text() == "initial\n"


def test_sync_repo_pull_success(tmp_path, monkeypatch, origin_repo):
    monkeypatch.setenv("ILI_GITHUB_TOKEN", "dummy-token")
    _patch_clone_url(monkeypatch, origin_repo)
    target = tmp_path / "pull_target"
    first = gps._sync_repo("octocat/demo", target)
    assert first["status"] == "cloned"

    # New commit on the remote, pushed via a separate checkout
    other_checkout = tmp_path / "_other"
    _git(["clone", str(origin_repo), str(other_checkout)], cwd=tmp_path)
    (other_checkout / "NEW.txt").write_text("new\n")
    _git(["add", "NEW.txt"], cwd=other_checkout)
    _git(["commit", "-m", "new state"], cwd=other_checkout)
    _git(["push", "origin", "main"], cwd=other_checkout)

    result = gps._sync_repo("octocat/demo", target)

    assert result["status"] == "pulled"
    assert (target / "NEW.txt").exists()


def test_sync_repo_pull_conflict_aborts_without_local_change(tmp_path, monkeypatch, origin_repo):
    monkeypatch.setenv("ILI_GITHUB_TOKEN", "dummy-token")
    _patch_clone_url(monkeypatch, origin_repo)
    target = tmp_path / "conflict_target"
    first = gps._sync_repo("octocat/demo", target)
    assert first["status"] == "cloned"

    # Locally diverging commit, not pushed
    (target / "README.md").write_text("local change\n")
    _git(["commit", "-am", "local change"], cwd=target)

    # Remote diverges too (different checkout, its own commit)
    other_checkout = tmp_path / "_other"
    _git(["clone", str(origin_repo), str(other_checkout)], cwd=tmp_path)
    (other_checkout / "README.md").write_text("remote change\n")
    _git(["commit", "-am", "remote change"], cwd=other_checkout)
    _git(["push", "origin", "main"], cwd=other_checkout)

    result = gps._sync_repo("octocat/demo", target)

    assert result["status"] == "pull_failed"
    # No merge, no discard: local state stays exactly as it was
    assert (target / "README.md").read_text() == "local change\n"


def test_sync_github_projects_wires_board_id_and_work_dir(tmp_path, monkeypatch):
    monkeypatch.setattr(gps, "PROJEKTE_BASE", tmp_path)
    fake_manifest = {
        "boards": [
            {"id": "a", "github_repo": "octocat/a"},
            {"id": "b", "github_repo": ""},
            {"id": "c"},
        ]
    }

    with patch.object(gps.ManifestRepository, "load", return_value=fake_manifest):
        with patch("github_project_sync._sync_repo") as mock_sync:
            mock_sync.return_value = {"full_name": "octocat/a", "status": "cloned"}
            result = gps.sync_github_projects()

    mock_sync.assert_called_once()
    called_args = mock_sync.call_args[0]
    assert called_args[0] == "octocat/a"
    assert called_args[1] == tmp_path / "a"
    assert len(result["synced"]) == 1
    assert result["synced"][0]["board_id"] == "a"
    assert result["errors"] == []
    assert result["skipped"] == []


def test_sync_github_projects_unknown_board_id(tmp_path, monkeypatch):
    monkeypatch.setattr(gps, "PROJEKTE_BASE", tmp_path)
    with patch.object(gps.ManifestRepository, "load", return_value={"boards": []}):
        result = gps.sync_github_projects(board_id="missing")

    assert result["synced"] == []
    assert result["errors"] == [{"board_id": "missing", "reason": "not_found"}]
