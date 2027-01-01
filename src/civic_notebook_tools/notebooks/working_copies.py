"""The local `.ipynb` working copy of a tracked `.py` notebook source (needs the `notebooks` extra)."""
from pathlib import Path

# The kernel is not stored in the tracked .py (see the project's jupytext.toml), so a fresh notebook names it
# here and JupyterLab opens it without asking which kernel to use.
KERNELSPEC = {"name": "python3", "display_name": "Python 3 (project environment)", "language": "python"}


def materialize(source: Path, destination: Path, kernelspec: dict = KERNELSPEC) -> None:
    import jupytext
    import nbformat

    if destination.exists():
        raise FileExistsError(f"Refusing to replace notebook: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    notebook = jupytext.read(source)
    notebook.metadata.setdefault("kernelspec", dict(kernelspec))
    nbformat.validate(notebook)
    nbformat.write(notebook, destination)
