import argparse
from pathlib import Path

import pytest

from civic_notebook_tools.commands.command_line import CommandGroup, CommandLine
from civic_notebook_tools.commands.describe import describe
from civic_notebook_tools.snapshot.base import SnapshotBase
from civic_notebook_tools.snapshot.cli import SnapshotCommands

EXPECTED = Path(__file__).parent / "expected_output" / "snapshot_commands.txt"


class Echo(CommandGroup):
    name = "echo"

    def __init__(self):
        self.ran = []

    def configure(self, parser):
        parser.add_argument("word")

    def run(self, args):
        self.ran.append(args.word)
        return 3


class Shout(Echo):
    name = "shout"


def test_the_snapshot_commands_and_options_are_the_expected_ones():
    """A change here changes what every project types: review it, then edit the expected file."""
    commands = SnapshotCommands()
    parser = argparse.ArgumentParser(prog="snapshot")
    commands.configure(parser)
    assert describe(parser, "snapshot") == EXPECTED.read_text()


def test_a_command_line_runs_the_group_named_and_returns_its_status():
    echo, shout = Echo(), Shout()
    line = CommandLine([echo, shout])
    assert line.main(["shout", "hi"]) == 3
    assert line.run_group("echo", ["there"]) == 3
    assert (echo.ran, shout.ran) == (["there"], ["hi"])


def test_two_groups_cannot_share_a_name():
    with pytest.raises(ValueError, match="same name"):
        CommandLine([Echo(), Echo()])


def test_a_group_run_on_its_own_is_called_by_its_name(capsys):
    with pytest.raises(SystemExit):
        SnapshotCommands().main(["--help"])
    out = capsys.readouterr().out
    assert out.startswith("usage: snapshot ") and "capture, review and explicitly accept" in out


def test_a_project_can_add_an_option_and_change_a_command(tmp_path, capsys):
    class Project(SnapshotCommands):
        def configure_verify(self, parser):
            super().configure_verify(parser)
            parser.add_argument("--quick", action="store_true")

        def make_adapter(self, args):
            return None

        def verify(self, adapter, args):
            return {"quick": args.quick}

    assert Project().main(["verify", "--quick"]) == 0
    assert '"quick": true' in capsys.readouterr().out


def test_the_adapter_need_not_read_a_report_registry(tmp_path):
    """A project with its own configuration subclasses SnapshotBase directly."""
    built = []

    class Own(SnapshotBase):
        def __init__(self, root, config, report=None):
            built.append((root, config, report))

        source_inputs = property(lambda self: [])

        def export_report(self, executed, mirror):
            pass

    class Project(SnapshotCommands):
        adapter_class = Own

        def verify(self, adapter, args):
            return {"adapter": type(adapter).__name__}

    assert Project().main(["--project-root", str(tmp_path), "verify"]) == 0
    assert built == [(tmp_path.resolve(), "config/reports.toml", None)]
