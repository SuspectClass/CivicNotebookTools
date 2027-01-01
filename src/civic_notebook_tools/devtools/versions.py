"""The tool and package versions a run depends on, for bug reports and validation records."""
from collections.abc import Iterable
import importlib.metadata
import subprocess
import sys

VERSIONED_PACKAGES = ("papermill", "jupytext", "nbformat", "nbconvert", "ipykernel", "ipython", "matplotlib", "pandas", "pillow")
VERSIONED_TOOLS = (("pandoc", "--version"), ("poetry", "--version"), ("git", "--version"))


def versions(packages: Iterable[str] = VERSIONED_PACKAGES,
             tools: Iterable[tuple[str, str]] = VERSIONED_TOOLS) -> dict[str, str]:
    found = {"python": sys.version.split()[0]}
    for package in packages:
        try:
            found[package] = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError:
            found[package] = "not installed"
    for tool, flag in tools:
        try:
            found[tool] = subprocess.run([tool, flag], capture_output=True, text=True, check=True).stdout.splitlines()[0]
        except (OSError, subprocess.CalledProcessError, IndexError):
            found[tool] = "not available"
    return found
