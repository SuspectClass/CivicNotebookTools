"""The modules stay severable: few third-party imports, and dependencies point one way."""
import ast
from pathlib import Path
import sys

PACKAGE = Path(__file__).parents[1] / "src" / "civic_notebook_tools"
# module -> the sibling modules it may import
ALLOWED = {"project": set(), "provenance": {"project"}, "authoring": {"project", "provenance"},
           "commands": set(), "snapshot": {"commands", "project", "provenance"},
           "storage": {"commands", "project", "provenance"},
           "gdrive": {"commands", "storage"},
           "reproduction": {"commands", "project", "provenance", "snapshot", "storage"},
           "runner": {"commands", "project", "provenance", "snapshot", "storage"},
           "notebooks": {"commands", "project", "snapshot"},
           "devtools": {"commands", "snapshot"},
           "export": {"authoring", "project", "provenance"}}
TOP_THIRD_PARTY = {"authoring": {"IPython", "matplotlib"},
                   "export": {"nbconvert", "nbformat"},
                   "snapshot": {"ipykernel", "jupytext", "papermill"}}  # module -> what its extra provides for the whole module
LAZY_THIRD_PARTY = {"jupytext", "nbformat", "pandas", "PIL"}  # imported inside a function or for type checking only
MODULE_LAZY = {"export": {"IPython"},
               "gdrive": {"google", "google_auth_oauthlib", "googleapiclient"}}  # the same, for one module only


def imports(tree):
    """(import node, is it at module level) for every import in a file."""
    top = set(map(id, tree.body))
    return [(node, id(node) in top) for node in ast.walk(tree) if isinstance(node, (ast.Import, ast.ImportFrom))]


def test_every_module_has_a_rule():
    assert {path.name for path in PACKAGE.iterdir() if path.is_dir() and path.name != "__pycache__"} == set(ALLOWED)


def test_imports():
    problems = []
    for module, allowed in ALLOWED.items():
        for path in (PACKAGE / module).rglob("*.py"):
            for node, at_top in imports(ast.parse(path.read_text())):
                if isinstance(node, ast.ImportFrom) and node.level:
                    if node.level > 1 and node.module.split(".")[0] not in allowed:
                        problems.append(f"{path.name} may not import {node.module}")
                    continue
                names = [node.module] if isinstance(node, ast.ImportFrom) else [alias.name for alias in node.names]
                for name in (n.split(".")[0] for n in names):
                    if name in sys.stdlib_module_names or name in TOP_THIRD_PARTY.get(module, set()):
                        continue
                    if at_top or name not in LAZY_THIRD_PARTY | MODULE_LAZY.get(module, set()):
                        problems.append(f"{path.name} imports {name}")
    assert problems == []
