"""`execute` and `clean-exports`: what a person types and what each runs."""
from pathlib import Path

import pytest

from civic_notebook_tools.commands.command_line import CommandLine
from civic_notebook_tools.commands.describe import describe
from civic_notebook_tools.storage.base import LocationError
from runner_project import CONFIG, Commands, DemoRunner, Project, make_runner_project

EXPECTED = Path(__file__).parent / "expected_output" / "run_commands.txt"
SECOND = """
[reports.second]
source = "notebooks/demo.py"
slug = "second"
title = "Second"
input_root = "inputs"
"""


@pytest.fixture
def root(tmp_path):
    root = make_runner_project(tmp_path / "project")
    (root / "config" / "reports.toml").write_text(CONFIG + SECOND)
    return root


@pytest.fixture
def ran(monkeypatch):
    calls = []
    monkeypatch.setattr(DemoRunner, "execute", lambda self, report_id, **kwargs: calls.append((report_id, kwargs)) or self.root)
    return calls


def run(root, command, *argv):
    return CommandLine([Commands()]).main([command, "--project-root", str(root), *argv])


def test_the_commands_and_options_are_the_expected_ones():
    assert describe(CommandLine([Commands()], prog="tool").parser(), "tool") == EXPECTED.read_text()


@pytest.mark.parametrize("argv, expected", [([], ["demo", "second"]), (["--report", "second"], ["second"])])
def test_execute_runs_every_report_unless_one_is_named(root, ran, argv, expected):
    assert run(root, "execute", *argv) == 0
    assert [report for report, _ in ran] == expected


def test_a_run_that_cannot_find_its_guide_publication_says_so_without_a_traceback(root, monkeypatch, capsys):
    def refuse(*args, **kwargs):
        raise LocationError("releases has no unused reservation for its next snapshot")

    monkeypatch.setattr(DemoRunner, "execute", refuse)
    assert run(root, "execute") == 2
    assert capsys.readouterr().err == "error: releases has no unused reservation for its next snapshot\n"


def test_an_unusable_tmpdir_is_refused(root, tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("TMPDIR", str(tmp_path / "missing"))
    assert run(root, "execute") == 2
    assert "cannot be used" in capsys.readouterr().err


@pytest.mark.parametrize("command", ["execute", "clean-exports"])
def test_a_command_run_on_its_own_is_named_for_itself(command, capsys):
    with pytest.raises(SystemExit):
        CommandLine([Commands()]).run_group(command, ["--help"])
    assert capsys.readouterr().out.startswith(f"usage: {command} [-h]")


def test_the_publishing_projects_run_is_the_runners(root, ran):
    project = Project().at(root)
    project.run_report("demo", output_root=Path("out"))
    assert ran == [("demo", {"input_root": None, "output_root": Path("out"), "parameters": None})]


def test_clean_exports_needs_the_report_it_is_to_delete(root, capsys):
    for name in ("demo", "second"):
        (root / "exports" / name).mkdir(parents=True)
    with pytest.raises(SystemExit):
        run(root, "clean-exports")
    assert "required: --report" in capsys.readouterr().err
    assert run(root, "clean-exports", "--report", "second") == 0
    assert [p.name for p in (root / "exports").iterdir()] == ["demo"]
