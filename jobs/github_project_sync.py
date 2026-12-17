#!/usr/bin/env python3
"""Syncs GitHub-Repo-Verknüpfungen mit lokalen Ordnern.

Iteriert Manifest-Einträge mit github_repo-Feld:
  - Ordner fehlt → Clone
  - Ordner ist Git-Repo → git pull --ff-only
  - Ordner existiert, aber nicht Git → Skip + Warning
  - Ordner ist Symlink → Skip (verhindert Traversal)

Einsatz:
  - Einzelnes Board: python3 jobs/github_project_sync.py --board dashboard
  - Alle: python3 jobs/github_project_sync.py [--dry-run]
  - Über API: POST /api/projects/github/sync
"""
import argparse
import json
import logging
import os
import subprocess
import sys
from pathlib import Path

# Dashboard-dir auf sys.path (bootstrap wie in Standalone-Jobs)
_DASHBOARD_DIR = Path(__file__).resolve().parents[1]
if str(_DASHBOARD_DIR) not in sys.path:
    sys.path.insert(0, str(_DASHBOARD_DIR))

from constants import PROJEKTE_BASE
from app.storage.manifest_repository import ManifestRepository

logging.basicConfig(
    level=logging.DEBUG,
    format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
)
log = logging.getLogger("dashboard.jobs.github_project_sync")


def _gh_token() -> str:
    """Personal access token für GitHub-Sync (Lesezugriff).

    Verwendet ILI_GITHUB_TOKEN statt GH_ADMIN_TOKEN, um Lesezugriff
    zu erzwingen: git clone (ohne Passwort für öffentliche Repos) und
    git pull benötigen keine Schreibrechte.
    """
    return os.environ.get("ILI_GITHUB_TOKEN", "").strip()


def _sync_repo(full_name: str, work_dir: Path, dry_run: bool = False) -> dict:
    """Synced ein einzelnes GitHub-Repo.

    Returns: {"status": "cloned|pulled|skipped|error", ...}
    """
    full_name = (full_name or "").strip()
    if not full_name or "/" not in full_name:
        return {"full_name": full_name, "status": "skipped", "reason": "invalid_name"}

    # Symlinks ignorieren (Sicherheit)
    if work_dir.is_symlink():
        return {
            "full_name": full_name,
            "work_dir": str(work_dir),
            "status": "skipped",
            "reason": "symlink",
        }

    # Case 1: Ordner existiert nicht → Clone
    if not work_dir.exists():
        if dry_run:
            return {
                "full_name": full_name,
                "work_dir": str(work_dir),
                "status": "would_clone",
            }

        token = _gh_token()
        if not token:
            log.error("github_project_sync: ILI_GITHUB_TOKEN fehlt — kann nicht clonen")
            return {
                "full_name": full_name,
                "work_dir": str(work_dir),
                "status": "error",
                "reason": "ILI_GITHUB_TOKEN missing",
            }

        clone_url = f"https://github.com/{full_name}.git"
        work_dir.mkdir(parents=True, exist_ok=True)

        # ASKPASS-Skript in tempfile (nicht /tmp/.gh_askpass.sh — Race Condition
        # bei parallel laufenden Syncs, siehe app/services/github_import_service.py).
        import tempfile
        with tempfile.NamedTemporaryFile(mode="w", suffix=".sh", delete=False) as f:
            f.write('#!/bin/sh\necho "$GH_TOKEN"\n')
            askpass_script = Path(f.name)
        askpass_script.chmod(0o700)

        env = {
            "GIT_ASKPASS": str(askpass_script),
            "GIT_TERMINAL_PROMPT": "0",
            "GH_TOKEN": token,
        }

        try:
            result = subprocess.run(
                ["git", "clone", clone_url, str(work_dir)],
                env={**subprocess.os.environ, **env},
                capture_output=True,
                text=True,
                timeout=120,
            )
            if result.returncode != 0:
                log.error("git clone fehlgeschlagen für %s: %s", full_name, result.stderr[:200])
                return {
                    "full_name": full_name,
                    "work_dir": str(work_dir),
                    "status": "error",
                    "reason": f"clone failed: {result.stderr[:100]}",
                }
            log.info("github_project_sync: geklont %s → %s", full_name, work_dir)
            return {
                "full_name": full_name,
                "work_dir": str(work_dir),
                "status": "cloned",
            }
        except subprocess.TimeoutExpired:
            return {
                "full_name": full_name,
                "work_dir": str(work_dir),
                "status": "error",
                "reason": "clone timeout",
            }
        except Exception as e:
            return {
                "full_name": full_name,
                "work_dir": str(work_dir),
                "status": "error",
                "reason": str(e)[:100],
            }
        finally:
            try:
                askpass_script.unlink(missing_ok=True)
            except Exception:
                pass

    # Case 2: Ordner existiert und ist Git-Repo → Pull
    if (work_dir / ".git").exists():
        if dry_run:
            return {
                "full_name": full_name,
                "work_dir": str(work_dir),
                "status": "would_pull",
            }

        try:
            result = subprocess.run(
                ["git", "-C", str(work_dir), "pull", "--ff-only"],
                capture_output=True,
                text=True,
                timeout=60,
            )
            if result.returncode != 0:
                log.warning("git pull fehlgeschlagen für %s: %s", full_name, result.stderr[:200])
                return {
                    "full_name": full_name,
                    "work_dir": str(work_dir),
                    "status": "pull_failed",
                    "reason": result.stderr[:100] if result.stderr else "unknown",
                }
            log.info("github_project_sync: gepullt %s", full_name)
            return {
                "full_name": full_name,
                "work_dir": str(work_dir),
                "status": "pulled",
            }
        except Exception as e:
            return {
                "full_name": full_name,
                "work_dir": str(work_dir),
                "status": "error",
                "reason": str(e)[:100],
            }

    # Case 3: Ordner existiert, aber nicht Git-Repo
    log.warning("github_project_sync: Ordner existiert, aber nicht Git-Repo: %s", work_dir)
    return {
        "full_name": full_name,
        "work_dir": str(work_dir),
        "status": "skipped",
        "reason": "not_a_git_repo",
    }


def sync_github_projects(board_id: str | None = None, dry_run: bool = False) -> dict:
    """Syncs alle oder ein einzelnes Board mit GitHub-Repos.

    Returns: {synced: [...], errors: [...], skipped: [...]}
    """
    manifest_repo = ManifestRepository()
    manifest = manifest_repo.load()

    synced = []
    errors = []
    skipped = []

    boards = manifest.get("boards", [])
    if board_id:
        # Filtere auf einzelnes Board
        boards = [b for b in boards if b.get("id") == board_id]
        if not boards:
            log.warning("github_project_sync: Board %r nicht gefunden", board_id)
            return {
                "synced": [],
                "errors": [{"board_id": board_id, "reason": "not_found"}],
                "skipped": [],
            }

    for entry in boards:
        bid = entry.get("id")
        github_repo = entry.get("github_repo")

        if not github_repo:
            # Board hat keine github_repo-Verknüpfung
            continue

        work_dir = PROJEKTE_BASE / bid
        result = _sync_repo(github_repo, work_dir, dry_run=dry_run)

        result["board_id"] = bid

        if result["status"] in ("cloned", "pulled", "would_clone", "would_pull"):
            synced.append(result)
        elif result["status"] == "skipped":
            skipped.append(result)
        else:
            errors.append(result)

    log.info("github_project_sync: %d synced, %d errors, %d skipped", len(synced), len(errors), len(skipped))

    return {
        "synced": synced,
        "errors": errors,
        "skipped": skipped,
    }


def main():
    parser = argparse.ArgumentParser(description="GitHub-Projekt-Sync")
    parser.add_argument("--board", type=str, default="", help="Nur dieses Board synced")
    parser.add_argument("--dry-run", action="store_true", help="Nur berichten, nicht schreiben")
    args = parser.parse_args()

    result = sync_github_projects(
        board_id=args.board if args.board.strip() else None,
        dry_run=args.dry_run,
    )

    print(json.dumps(result, indent=2, default=str))
    sys.exit(0 if not result.get("errors") else 1)


if __name__ == "__main__":
    main()
