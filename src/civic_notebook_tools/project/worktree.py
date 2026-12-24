"""Locations kept outside Git, which a linked worktree shares with its main checkout."""
from pathlib import Path
import os
import subprocess


def _git(root: Path, *args: str) -> list[str]:
    """Output lines of ``git -C root args``; a Git failure is an error, not an empty answer."""
    result = subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True)
    if result.returncode:
        raise RuntimeError(f"git {' '.join(args)} failed in {root}: {result.stderr.strip()} "
                           "(NOTEBOOK_PROJECT_ROOT names the main checkout without asking Git)")
    return result.stdout.splitlines()


def shared_root(project_root: Path) -> Path:
    """The project root of the main checkout, when ``project_root`` is a linked Git worktree.

    ``NOTEBOOK_PROJECT_ROOT`` names it explicitly and wins. Otherwise Git is asked. Outside a
    Git repository, or with Git not installed, there is no worktree and this is ``project_root``
    itself. A Git command that fails inside a repository raises.
    """
    root = project_root.resolve()
    if override := os.environ.get("NOTEBOOK_PROJECT_ROOT"):
        return Path(override).expanduser().resolve()
    if not any((directory / ".git").exists() for directory in (root, *root.parents)):
        return root
    try:
        git_dir, common_dir = (Path(os.path.normpath(root / line)) for line in _git(root, "rev-parse", "--git-dir", "--git-common-dir"))
    except FileNotFoundError:  # Git is not installed
        return root
    if git_dir == common_dir:  # the main checkout (whatever its core.bare says)
        return root
    (top,) = _git(root, "rev-parse", "--show-toplevel")  # only a linked worktree has one to ask for
    return common_dir.parent / root.relative_to(top)


def location_base(project_root: Path, value: str | Path) -> Path:
    """The directory a relative location setting is measured from.

    A location inside the project (``exports``, ``.snapshots``) is measured from the project
    root. One that leaves it holds files kept outside Git, which a worktree shares with its main
    checkout, so it is measured from the main checkout (`shared_root`). After normalizing, a
    relative path leaves the project exactly when it starts with ``..``: ``../data``,
    ``../..`` and ``exports/../../x`` all do.
    """
    if Path(os.path.normpath(value)).parts[:1] == ("..",):
        return shared_root(project_root)
    return project_root.resolve()
