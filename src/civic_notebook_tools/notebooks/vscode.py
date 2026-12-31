"""Set up VS Code for a checkout (`.vscode/settings.json`)."""
import json
from pathlib import Path
import sys

# Ruff and Mypy report problems, as configured in pyproject.toml. Pylance keeps completion and hover only.
VSCODE_SETTINGS = {
    "python.analysis.ignore": ["*"],
    "ruff.importStrategy": "fromEnvironment",
    "mypy-type-checker.importStrategy": "fromEnvironment",
}
VSCODE_EXTENSIONS = ("ms-python.python", "ms-toolsai.jupyter", "caenrigen.jupytext-sync", "charliermarsh.ruff", "ms-python.mypy-type-checker")


def write_settings(root: Path, settings: dict = VSCODE_SETTINGS, extensions: tuple[str, ...] = VSCODE_EXTENSIONS) -> None:
    """Add this project's settings to .vscode/settings.json, keeping any others."""
    path = root / ".vscode" / "settings.json"
    existing: dict = {}
    if path.exists():
        try:
            existing = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as error:
            raise SystemExit(
                f"{path} is not plain JSON ({error}); it is unchanged. "
                "Remove its comments and trailing commas, then run this again."
            )
    # The environment running this task is the one VS Code should use, wherever Poetry created it.
    merged = {**existing, **settings, "python.defaultInterpreterPath": sys.executable}
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(merged, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {path}")
    print("Install the VS Code extensions: " + ", ".join(extensions))
    print(f"Then run 'Python: Select Interpreter' ({sys.executable}) and 'Developer: Reload Window'.")
