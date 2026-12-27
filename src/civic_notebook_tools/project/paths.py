"""Safe names, safe relative paths and input file patterns."""
from pathlib import Path
import re

from .ignore_patterns import matches_ignore_patterns


def safe_name(value: str) -> str:
    if not re.fullmatch(r"[a-z][a-z0-9_-]*", value):
        raise ValueError(f"Unsafe semantic name: {value!r}")
    return value


def relative_path(value: str) -> Path:
    path = Path(value)
    if not value or path.is_absolute() or ".." in path.parts or "\\" in value:
        raise ValueError(f"Expected a safe relative path: {value!r}")
    return path


def location_path(value: str) -> Path:
    """A directory setting, relative to the project root, that may leave the project.

    Data, outputs and snapshots can live beside the repository (``../data``), so ``..``
    is allowed; absolute paths are not, because they would tie the config to one machine.
    """
    path = Path(value)
    if not value or path.is_absolute() or "\\" in value:
        raise ValueError(f"Expected a relative directory path (it may start with ..): {value!r}")
    return path


def expand_inputs(directory: Path, patterns: list[str]) -> list[Path]:
    """The input files a report declares: exact names, or glob patterns (``*``, ``?``, ``**``).

    Every entry must match at least one file; directories are not inputs, nor are operating-system files
    (`ignore_patterns`). Sorted, no duplicates.
    """
    files: set[Path] = set()
    missing = []
    for pattern in patterns:
        matches = [path for path in directory.glob(pattern) if path.is_file() and not matches_ignore_patterns(path)]
        if not matches:
            missing.append(pattern)
        files.update(matches)
    if missing:
        label = "Required input is missing" if len(missing) == 1 else "Required inputs are missing"
        if not directory.is_dir():
            found = "the directory does not exist"
        else:
            names = sorted(path.name for path in directory.iterdir())
            found = ("it holds " + ", ".join(names[:12]) + (" ..." if len(names) > 12 else "")) if names else "it is empty"
        raise FileNotFoundError(f"{label}: {', '.join(missing)} under {directory} ({found})")
    return sorted(files)
