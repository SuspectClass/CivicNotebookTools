"""The modules stay severable: standard library only, and dependencies point one way."""
import ast
from pathlib import Path
import sys

PACKAGE = Path(__file__).parents[1] / "src" / "civic_notebook_tools"
ALLOWED = {"project": set(), "provenance": {"project"}}  # module -> the sibling modules it may import
LAZY_THIRD_PARTY = {"jupytext"}  # imported inside a function only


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
                    if name not in sys.stdlib_module_names and not (name in LAZY_THIRD_PARTY and not at_top):
                        problems.append(f"{path.name} imports {name}")
    assert problems == []
