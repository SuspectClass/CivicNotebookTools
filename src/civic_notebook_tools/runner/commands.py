"""`poe execute` and `poe clean-exports`."""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

from ..commands import labels
from ..commands.command_line import CommandGroup
from ..provenance.run_manifest import commit_summary
from ..snapshot.temporary import unusable_tmpdir
from ..storage.base import StorageError
from .runner import Runner


class RunCommands(CommandGroup):
    """Two top-level commands.

    Each has a `configure_<name>` method that adds its arguments, and a `run_<name>` method; override either
    (`clean-exports` is `configure_clean_exports` and `run_clean_exports`). The work is `runner_class`'s.
    """

    name = "execute"
    command_names = ("execute", "clean-exports")
    summaries = {
        "execute": "Run every report (or one with --report) in a fresh kernel, into <output_root>/<report>/",
        "clean-exports": "Delete the output directories of the configured reports (all, or one with --report)",
    }
    runner_class: type[Runner] = Runner

    def options(self, command: str) -> dict:
        """The keyword arguments of the command's parser."""
        return {"description": self.summaries[command]}

    def add_command(self, command: str, parser: argparse.ArgumentParser) -> None:
        getattr(self, "configure_" + command.replace("-", "_"))(parser)
        parser.set_defaults(group=self, run_command=command)

    def add_commands(self, commands) -> None:
        for command in self.command_names:
            self.add_command(command, commands.add_parser(command, help=self.summaries[command],
                                                          **self.options(command)))

    def run_command(self, command: str, argv: list[str] | None = None) -> int:
        parser = argparse.ArgumentParser(prog=command, **self.options(command))
        self.add_command(command, parser)
        return self.run(parser.parse_args(argv))

    def main(self, argv: list[str] | None = None) -> int:
        """Run one of the commands: `main(["execute", "--report", ID])`."""
        args = list(sys.argv[1:] if argv is None else argv)
        if not args or args[0] not in self.command_names:
            print(f"usage: {{{','.join(self.command_names)}}} [options]", file=sys.stderr)
            return 2
        return self.run_command(args[0], args[1:])

    def run(self, args: argparse.Namespace) -> int:
        if problem := unusable_tmpdir():
            print(f"error: {problem}", file=sys.stderr)
            return 2
        try:
            status: int = getattr(self, "run_" + args.run_command.replace("-", "_"))(args)
        except StorageError as error:
            print(f"error: {error}", file=sys.stderr)
            return 2
        except (ValueError, OSError, RuntimeError, KeyError, TypeError, subprocess.CalledProcessError) as error:
            print(f"{type(error).__name__}: {error}", file=sys.stderr)
            return 2
        return status

    def runner(self, args: argparse.Namespace) -> Runner:
        """The runner a command uses; override to give it the options a project added."""
        return self.runner_class(args.project_root.resolve(), args.config)

    def configure_common(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("--project-root", type=Path, default=Path.cwd(),
                            help="Project root (default: the current directory)")
        parser.add_argument("--config", default="config/reports.toml",
                            help="Report config, relative to the project root (default: config/reports.toml)")

    # -- execute ---------------------------------------------------------------------------------

    def configure_execute(self, parser):
        self.configure_common(parser)
        parser.add_argument("--report", help="Only this report (default: every configured report)")
        parser.add_argument("--input-root", type=Path, help="Read the inputs here (default: the report's input_root)")
        parser.add_argument("--output-root", type=Path,
                            help="Where report directories go (default: the report's own exports)")
        parser.add_argument("--no-git", action="store_true", help="Do not record Git provenance (for a broken Git)")
        parser.add_argument("--no-lock-check", action="store_true",
                            help="Run even if the installed packages differ from poetry.lock")
        parser.add_argument("--parameters", default="{}", help="JSON object of declared non-secret report parameters")
        parser.add_argument("--timeout", type=int,
                            help="Seconds a notebook cell may run (default: [snapshot] timeout in the config, else the project's)")

    def before_report(self, report_id: str) -> None:
        """Called before each report is run."""

    def run_execute(self, args) -> int:
        runner = self.runner(args)
        for report_id in [args.report] if args.report else runner.report_ids():  # the first failure stops the rest
            self.before_report(report_id)
            exports = runner.execute(report_id, input_root=args.input_root, output_root=args.output_root,
                                     parameters=json.loads(args.parameters), timeout=args.timeout,
                                     skip_git=args.no_git, check_lock=not args.no_lock_check)
            print("\nRun successful")
            labels.show(("Commit", commit_summary(exports)), ("Exports", exports))
        return 0

    # -- clean-exports ---------------------------------------------------------------------------

    def configure_clean_exports(self, parser):
        self.configure_common(parser)
        parser.add_argument("--report", help="Only this report (default: every configured report)")

    def run_clean_exports(self, args) -> int:
        removed = self.runner(args).clean_exports(args.report)
        print("\n".join(f"Removed {path}" for path in removed) or "Nothing to remove.")
        return 0
