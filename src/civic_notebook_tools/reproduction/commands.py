"""`poe compare-exports`, `reproduce`, `checkout-run`, `build-and-publish` and `reproduce-published`."""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

from ..commands.command_line import CommandGroup
from ..snapshot.adapter import RegistrySnapshotAdapter
from ..snapshot.temporary import unusable_tmpdir
from ..storage.cli import PublicationCommands
from ..storage.data_cli import DataCommands
from ..storage.publishing_project import PublishingProject
from . import compare, publish_cli, reproduce


def _common(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--project-root", type=Path, default=Path.cwd(), help="Project root (default: the current directory)")
    parser.add_argument("--config", default="config/reports.toml",
                        help="Report config, relative to the project root (default: config/reports.toml)")


class ReproductionCommands(CommandGroup):
    """Five top-level commands.

    Each has a `configure_<name>` method that adds its arguments, and a `run_<name>` method; override either
    (`checkout-run` is `configure_checkout_run` and `run_checkout_run`). The rerun and the build are the
    project's `run_report`; the checkout is looked at through `adapter_class`, the
    project's snapshot adapter. Give the project's `publications` and `data` groups if it has changed them, so
    that `build-and-publish` and `reproduce-published` push and pull the same way.
    """

    name = "reproduce"
    command_names = ("compare-exports", "reproduce", "checkout-run", "build-and-publish", "reproduce-published")
    summaries = {
        "compare-exports": "Compare a published run's exports with a rerun's",
        "reproduce": "Rerun a pulled run from the code it names and compare",
        "checkout-run": "Move to the commit and lockfile a pulled run names",
        "build-and-publish": "Rebuild and publish reports, checking each step",
        "reproduce-published": "Pull a publication, rerun its report and compare",
    }
    # What a command is called in its usage line, where that is not its name.
    programs = {"reproduce": "reproduce run", "checkout-run": "reproduce checkout"}
    adapter_class: type = RegistrySnapshotAdapter
    publisher_class: type[publish_cli.Publisher] = publish_cli.Publisher

    def __init__(self, project: PublishingProject, *, publications: PublicationCommands | None = None,
                 data: DataCommands | None = None):
        self.project = project
        self.publications = publications or PublicationCommands(project)
        self.data = data or DataCommands(project)

    # -- the command line ----------------------------------------------------------------------

    def options(self, command: str) -> dict:
        """The keyword arguments of the command's parser."""
        if command == "compare-exports":
            return {"description": compare.__doc__, "formatter_class": argparse.RawDescriptionHelpFormatter}
        if command == "build-and-publish":
            return {"description": "Run a report as a sealed run into its exports folder (replaced only if the run "
                                   "succeeds), then publish it to a location. Every check is on unless turned off."}
        if command == "reproduce-published":
            return {"description": "Pull a publication, rerun its report from this checkout and compare. This "
                                   "checkout is never moved; from a commit other than the one that made the "
                                   "publication it still runs, with a note saying so."}
        return {}

    def add_command(self, command: str, parser: argparse.ArgumentParser) -> None:
        getattr(self, "configure_" + command.replace("-", "_"))(parser)
        parser.set_defaults(group=self, reproduction_command=command)

    def add_commands(self, commands) -> None:
        for command in self.command_names:
            self.add_command(command, commands.add_parser(command, help=self.summaries.get(command),
                                                          **self.options(command)))

    def run_command(self, command: str, argv: list[str] | None = None) -> int:
        parser = argparse.ArgumentParser(prog=self.programs.get(command, command), **self.options(command))
        self.add_command(command, parser)
        return self.run(parser.parse_args(argv))

    def main(self, argv: list[str] | None = None) -> int:
        """Run one of the commands: `main(["reproduce", BASELINE])`."""
        args = list(sys.argv[1:] if argv is None else argv)
        if not args or args[0] not in self.command_names:
            print(f"usage: {{{','.join(self.command_names)}}} [options]", file=sys.stderr)
            return 2
        return self.run_command(args[0], args[1:])

    def run(self, args: argparse.Namespace) -> int:
        if problem := unusable_tmpdir():
            print(f"error: {problem}", file=sys.stderr)
            return 2
        status: int = getattr(self, "run_" + args.reproduction_command.replace("-", "_"))(args)
        return status

    # -- compare-exports -------------------------------------------------------------------------

    def configure_compare_exports(self, parser):
        parser.add_argument("--project-root", type=Path, default=Path.cwd(),
                            help="Explicit project root; defaults to the invocation directory")
        parser.add_argument("baseline", type=Path, help="Sealed exports folder to compare against, e.g. a pulled run")
        parser.add_argument("candidate", type=Path, nargs="?",
                            help="Sealed exports folder to check (default: the report's own exports folder)")
        parser.add_argument("--review", type=Path, help="Write an HTML review of the differences here")

    def run_compare_exports(self, args) -> int:
        try:
            root = args.project_root.resolve()
            candidate = args.candidate or compare.report_exports(self.project.at(root),
                                                                 args.baseline.expanduser().resolve())
            comparison = compare.compare_exports(args.baseline, candidate, project_root=root,
                                                 adapter_class=self.adapter_class, review=args.review)
        except compare.CompareError as error:
            print(f"error: {error}", file=sys.stderr)
            return 2
        print(compare.report(comparison, review=args.review))
        return 0 if comparison.identical else 1

    # -- reproduce and checkout-run --------------------------------------------------------------

    def _hidden_root(self, parser):
        # `reproduce run` and `reproduce checkout` took this before the subcommand, so their help never listed it.
        parser.add_argument("--project-root", type=Path, default=Path.cwd(), help=argparse.SUPPRESS)

    def configure_reproduce(self, parser):
        self._hidden_root(parser)
        parser.add_argument("baseline", type=Path, help="The pulled run (a sealed exports folder)")
        parser.add_argument("--review", type=Path, help="Write an HTML review of any differences here")
        parser.add_argument("--force", action="store_true", help="Rerun even if this checkout is not what made the run")
        parser.add_argument("--input-root", type=Path,
                            help="Read the inputs here (default: download the data the publication names)")
        parser.add_argument("--keep", action="store_true",
                            help="Keep the rerun and downloaded data after an identical result")

    def run_reproduce(self, args) -> int:
        try:
            return reproduce.reproduce(
                args.baseline, project=self.project.at(args.project_root), adapter_class=self.adapter_class,
                review=args.review, force=args.force,
                input_root=args.input_root.expanduser().resolve() if args.input_root else None, keep=args.keep)
        except compare.CompareError as error:
            print(f"error: {error}", file=sys.stderr)
            return 2

    def configure_checkout_run(self, parser):
        self._hidden_root(parser)
        parser.add_argument("baseline", type=Path, help="The pulled run (a sealed exports folder)")

    def run_checkout_run(self, args) -> int:
        try:
            return reproduce.checkout_run(args.baseline, root=args.project_root.resolve())
        except compare.CompareError as error:
            print(f"error: {error}", file=sys.stderr)
            return 2

    # -- build-and-publish and reproduce-published -----------------------------------------------

    def publisher(self, args) -> publish_cli.Publisher:
        return self.publisher_class(self.project.at(args.project_root, args.config), publications=self.publications,
                                    data=self.data, adapter_class=self.adapter_class)

    def configure_build_and_publish(self, parser):
        parser.add_argument("--to", help="The location to publish to, or a folder (default: the location that declares --report)")
        parser.add_argument("--report", action="append", default=[],
                            help="Report id; needed only when the location does not say which. Repeat to publish several, "
                                 "each to its guide_location")
        parser.add_argument("--all", action="store_true", help="Every report with a guide_location, one at a time")
        parser.add_argument("--skip-report", action="append", default=[],
                            help="With --all: leave this report out (repeatable)")
        _common(parser)
        parser.add_argument("--output-root", type=Path,
                            help="Build into <DIR>/<report id> and publish from there, leaving the report's exports alone")
        parser.add_argument("--skip-build", action="store_true", help="Publish what is already built, without running the report")
        parser.add_argument("--no-compare-published", action="store_true",
                            help="Do not compare with what the location holds now; publish without that question")
        parser.add_argument("--no-push-data", action="store_true",
                            help="Do not publish the input data; check that the published data holds the run's inputs")
        parser.add_argument("--no-check-reproduce", action="store_true", help="Do not pull the publication back and rerun it")
        parser.add_argument("--allow-extra-files", action="store_true",
                            help="Publish although the exports folder has files the run did not record (they are not sent)")
        parser.add_argument("--dir", help="Pull into this new folder for the rerun (kept only with --keep)")
        parser.add_argument("--keep", action="store_true", help="Keep the copy pulled for the rerun, and the rerun")
        parser.add_argument("--dry-run", action="store_true", help="Run the checks and print the steps, change nothing")
        parser.add_argument("--yes", action="store_true", help="Ask nothing, and publish even if nothing changed")

    def run_build_and_publish(self, args) -> int:
        return self.publisher(args).build_and_publish(args)

    def configure_reproduce_published(self, parser):
        parser.add_argument("--from", dest="source", required=True, help="The location to pull from, or a folder")
        parser.add_argument("--report", help="Report id; needed only when the location does not say which")
        _common(parser)
        parser.add_argument("--dir", help="Pull into this new or empty folder, not a temporary one; deleted unless --keep")
        parser.add_argument("--keep", action="store_true",
                            help="Keep the pulled copy and the rerun, and print where they are")

    def run_reproduce_published(self, args) -> int:
        return self.publisher(args).reproduce_published(args.report, args.source, directory=args.dir, keep=args.keep)
