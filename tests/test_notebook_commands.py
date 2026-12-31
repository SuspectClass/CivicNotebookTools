"""`materialize`, `sync`, `notebook` and `vscode`: what a person types and what each does."""
import json
from pathlib import Path
import sys

import pytest

from civic_notebook_tools.commands.command_line import CommandLine
from civic_notebook_tools.commands.describe import describe
from civic_notebook_tools.notebooks import commands as notebook_commands
from civic_notebook_tools.notebooks.commands import NotebookCommands
from civic_notebook_tools.notebooks.vscode import VSCODE_EXTENSIONS, VSCODE_SETTINGS, write_settings
from civic_notebook_tools.notebooks.working_copies import KERNELSPEC, materialize

EXPECTED = Path(__file__).parent / "expected_output" / "notebook_commands.txt"
CONFIG = """
[reports.demo]
source = "notebooks/demo.py"
title = "Demo"
input_root = "inputs"

[reports.variant]
source = "notebooks/demo.py"
title = "Variant"
input_root = "inputs"

[reports.other]
source = "notebooks/other.py"
title = "Other"
input_root = "inputs"
"""
SOURCE = '# %% tags=["parameters"]\nVALUE = 1\n'


@pytest.fixture
def root(tmp_path):
    for name, text in (("config/reports.toml", CONFIG), ("notebooks/demo.py", SOURCE), ("notebooks/other.py", SOURCE),
                       ("jupytext.toml", 'formats = "ipynb,py:percent"\n')):
        (tmp_path / name).parent.mkdir(exist_ok=True)
        (tmp_path / name).write_text(text)
    return tmp_path


def run(root, command, *argv):
    return CommandLine([NotebookCommands()]).run_group(command, ["--project-root", str(root), *argv])


def copies(root):
    return sorted(p.name for p in (root / "notebooks").glob("*.ipynb"))


def test_the_commands_and_options_are_the_expected_ones():
    assert describe(CommandLine([NotebookCommands()], prog="tool").parser(), "tool") == EXPECTED.read_text()


def test_materialize_keeps_tags_names_a_kernel_and_refuses_to_overwrite(root):
    target = root / "copy.ipynb"
    materialize(root / "notebooks" / "demo.py", target)
    notebook = json.loads(target.read_text())
    assert notebook["metadata"]["kernelspec"] == KERNELSPEC
    assert notebook["cells"][0]["metadata"]["tags"] == ["parameters"]
    with pytest.raises(FileExistsError):
        materialize(root / "notebooks" / "demo.py", target)


def test_materialize_creates_every_notebook_and_keeps_existing_copies(root):
    (root / "notebooks" / "demo.ipynb").write_text("edited")
    assert run(root, "materialize") == 0
    assert (root / "notebooks" / "demo.ipynb").read_text() == "edited"
    assert copies(root) == ["demo.ipynb", "other.ipynb"]


def test_materialize_of_one_report_writes_beside_its_own_source_and_refuses_an_existing_copy(root, capsys):
    assert run(root, "materialize", "--report", "other") == 0
    assert copies(root) == ["other.ipynb"]
    assert run(root, "materialize", "--report", "other") == 2
    assert "Refusing to replace" in capsys.readouterr().err


def test_a_destination_needs_one_notebook(root, capsys):
    assert run(root, "materialize", "--destination", "x.ipynb") == 2
    assert "add --report" in capsys.readouterr().err
    assert run(root, "materialize", "--report", "demo", "--destination", "x.ipynb") == 0
    assert (root / "x.ipynb").is_file()


def test_sync_covers_every_notebook_once(root):
    assert run(root, "sync") == 0
    assert copies(root) == ["demo.ipynb", "other.ipynb"]


def test_notebook_opens_every_report_and_passes_jupyter_its_arguments(root, monkeypatch):
    called = []
    monkeypatch.setattr(notebook_commands.subprocess, "run", lambda command, **kwargs: called.append(command))
    assert run(root, "notebook", "--no-browser") == 0
    assert [Path(part).name for part in called[-1][-3:]] == ["demo.ipynb", "other.ipynb", "--no-browser"]


@pytest.mark.parametrize("command", ["materialize", "sync", "vscode"])
def test_other_commands_refuse_unknown_arguments(root, command):
    with pytest.raises(SystemExit):
        run(root, command, "--no-browser")


def test_an_unusable_tmpdir_is_refused(root, monkeypatch, capsys):
    monkeypatch.setenv("TMPDIR", str(root / "missing"))
    assert run(root, "materialize") == 2
    assert "cannot be used" in capsys.readouterr().err


def test_vscode_keeps_other_settings(tmp_path):
    path = tmp_path / ".vscode" / "settings.json"
    path.parent.mkdir()
    path.write_text('{"editor.rulers": [120]}')
    write_settings(tmp_path)
    assert json.loads(path.read_text()) == {
        "editor.rulers": [120], **VSCODE_SETTINGS, "python.defaultInterpreterPath": sys.executable}


def test_vscode_leaves_a_file_it_cannot_parse(tmp_path):
    path = tmp_path / ".vscode" / "settings.json"
    path.parent.mkdir()
    path.write_text("// mine\n{}")
    with pytest.raises(SystemExit):
        write_settings(tmp_path)
    assert path.read_text() == "// mine\n{}"


def test_the_vscode_command_writes_new_settings_under_the_project_root(tmp_path, capsys):
    assert run(tmp_path, "vscode") == 0
    assert json.loads((tmp_path / ".vscode" / "settings.json").read_text()) == {
        **VSCODE_SETTINGS, "python.defaultInterpreterPath": sys.executable}
    output = capsys.readouterr().out
    assert sys.executable in output
    assert all(extension in output for extension in VSCODE_EXTENSIONS)
