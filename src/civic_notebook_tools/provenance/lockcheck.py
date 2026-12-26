"""Check that the installed environment is the one poetry.lock describes.

A manifest records the lockfile's hash, so it can only vouch for the environment if the
packages that actually ran match that lockfile. `drift` lists every difference; an empty
list means every installed package is in the lock at a locked version, and every package the
lock takes from Git is installed from the locked commit (a version number cannot tell two apart).
"""

from __future__ import annotations

import importlib.metadata
import json
import re
import tomllib
from collections.abc import Iterable
from pathlib import Path

# Installed alongside the environment rather than by the lock. The project's own package and
# anything listed in pyproject.toml's `[tool.notebook-project] unlocked_packages` are ignored too.
UNLOCKED = {"pip", "setuptools", "wheel"}


def normalized(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def locked_versions(lock: Path) -> dict[str, set[str]]:
    """``{package: versions}`` from poetry.lock (a package can be locked at several versions)."""
    packages: dict[str, set[str]] = {}
    for entry in tomllib.loads(lock.read_text(encoding="utf-8")).get("package", []):
        packages.setdefault(normalized(entry["name"]), set()).add(entry["version"])
    return packages


def locked_commits(lock: Path) -> dict[str, str]:
    """``{package: commit}`` for the packages poetry.lock takes from Git."""
    return {normalized(entry["name"]): entry["source"]["resolved_reference"]
            for entry in tomllib.loads(lock.read_text(encoding="utf-8")).get("package", [])
            if entry.get("source", {}).get("type") == "git"}


def installed_commit(dist: importlib.metadata.Distribution) -> str | None:
    """The Git commit a package was installed from, or None if it was not installed from Git."""
    text = dist.read_text("direct_url.json")
    commit: str | None = json.loads(text).get("vcs_info", {}).get("commit_id") if text else None
    return commit


def drift(lock: Path, ignore: Iterable[str] = ()) -> list[str]:
    """Differences between the installed packages and the lock, one line each."""
    locked = locked_versions(lock)
    commits = locked_commits(lock)
    skipped = UNLOCKED | {normalized(name) for name in ignore}
    problems = []
    for dist in importlib.metadata.distributions():
        name = normalized(dist.metadata["Name"] or "")
        if not name or name in skipped:
            continue
        if name not in locked:
            problems.append(f"{name} {dist.version} is installed but not in the lock")
        elif dist.version not in locked[name]:
            problems.append(f"{name} {dist.version} is installed, the lock has {', '.join(sorted(locked[name]))}")
        elif name in commits and (found := installed_commit(dist)) != commits[name]:
            where = f"commit {found[:12]}" if found else "something other than Git"
            problems.append(f"{name} is installed from {where}, the lock has commit {commits[name][:12]}")
    return sorted(problems)


def require_locked_environment(root: Path) -> bool | None:
    """True when the installed packages match ``poetry.lock``; None when there is no lock to check.

    Raises with each difference, so a manifest that records the lock's hash can be trusted
    to describe the environment that actually ran. The project's own package (from
    ``pyproject.toml``) and ``[tool.notebook-project] unlocked_packages`` are not checked.
    """
    lock = root / "poetry.lock"
    if not lock.is_file():
        return None
    pyproject = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8")) if (root / "pyproject.toml").is_file() else {}
    ignore = [pyproject.get("project", {}).get("name", ""), *pyproject.get("tool", {}).get("notebook-project", {}).get("unlocked_packages", [])]
    if problems := drift(lock, ignore):
        raise RuntimeError("The installed environment does not match poetry.lock (run `poetry sync`):\n  "
                           + "\n  ".join(problems))
    return True
