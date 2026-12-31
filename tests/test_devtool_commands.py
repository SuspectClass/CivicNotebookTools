"""`hygiene`, `versions` and `worktree-remove`: what a person types and what each does."""
from pathlib import Path
import subprocess

import pytest

from civic_notebook_tools.commands.command_line import CommandLine
from civic_notebook_tools.commands.describe import describe
from civic_notebook_tools.devtools import commands as devtool_commands
from civic_notebook_tools.devtools.commands import DevToolCommands

EXPECTED = Path(__file__).parent / "expected_output" / "devtool_commands.txt"


def run(command, *argv, group=None):
    return CommandLine([group or DevToolCommands()]).run_group(command, list(argv))


def test_the_commands_and_options_are_the_expected_ones():
    assert describe(CommandLine([DevToolCommands()], prog="tool").parser(), "tool") == EXPECTED.read_text()


@pytest.fixture
def repo(tmp_path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    return tmp_path


def track(repo, name):
    (repo / name).parent.mkdir(parents=True, exist_ok=True)
    (repo / name).write_text("x")
    subprocess.run(["git", "-C", str(repo), "add", "-f", name], check=True)


def test_hygiene_passes_a_clean_project(repo):
    track(repo, "src/data/schema.py")
    assert run("hygiene", "--project-root", str(repo)) == 0


@pytest.mark.parametrize("name", ["data/a.csv", "exports/r/report.md", "notebooks/a.ipynb", "config/.env.local"])
def test_hygiene_refuses_generated_or_private_files(repo, name, capsys):
    track(repo, name)
    assert run("hygiene", "--project-root", str(repo)) == 2
    assert name in capsys.readouterr().err


def test_a_project_lists_its_own_packages(tmp_path, capsys):
    class Commands(DevToolCommands):
        versioned_packages = ("pytest", "no-such-package")
        versioned_tools = (("no-such-tool", "--version"),)

    assert run("versions", "--project-root", str(tmp_path), group=Commands()) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0].startswith("python: ") and lines[1].startswith("pytest: ")
    assert lines[2:] == ["no-such-package: not installed", "no-such-tool: not available"]


def test_an_unusable_tmpdir_is_refused(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("TMPDIR", str(tmp_path / "missing"))
    assert run("versions", "--project-root", str(tmp_path)) == 2
    assert "cannot be used" in capsys.readouterr().err


def test_worktree_remove_is_given_what_was_typed(monkeypatch):
    called = []
    monkeypatch.setattr(devtool_commands.worktree_remove, "remove",
                        lambda target, cwd, **options: called.append((target, options)))
    assert run("worktree-remove", "work", "--delete-branch") == 0
    assert called == [("work", {"force": False, "delete_branch": True})]


def test_a_refusal_is_reported_without_a_traceback(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    assert run("worktree-remove", "work") == 1
    assert "Not inside a Git repository" in capsys.readouterr().err
