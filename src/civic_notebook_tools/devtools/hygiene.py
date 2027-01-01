"""Check that generated or private files are not tracked by Git."""
from collections.abc import Collection
from pathlib import Path
import subprocess

FORBIDDEN_FOLDERS = frozenset({"data", "exports", ".runs", ".notebook-baselines", ".snapshots", ".venv"})


def hygiene(root: Path, forbidden: Collection[str] = FORBIDDEN_FOLDERS) -> None:
    """Refuse tracked files in the `forbidden` top-level folders, notebooks and `.env` files."""
    paths = subprocess.check_output(["git", "ls-files", "-z"], cwd=root).decode().split("\0")
    bad = [p for p in paths if p and (Path(p).parts[0] in forbidden or p.endswith(".ipynb") or Path(p).name.startswith(".env"))]
    if bad:
        raise ValueError(f"Generated/private paths are tracked: {bad}")
