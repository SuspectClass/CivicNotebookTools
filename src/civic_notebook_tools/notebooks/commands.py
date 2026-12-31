"""`poe materialize`, `poe sync`, `poe notebook` and `poe vscode`."""
from __future__ import annotations

import argparse
from pathlib import Path
import subprocess
import sys

from ..commands.command_line import CommandSet
from ..project.registry import ReportRegistry
from ..snapshot.temporary import unusable_tmpdir
from .vscode import VSCODE_EXTENSIONS, VSCODE_SETTINGS, write_settings
from .working_copies import KERNELSPEC, materialize


class NotebookCommands(CommandSet):
    """Four top-level commands, over the reports of `registry_class` (a project sets its own)."""

    name = "materialize"
    command_names = ("materialize", "sync", "notebook", "vscode")
    summaries = {
        "materialize": "Create each notebook's local .ipynb working copy from its tracked source (never overwrites)",
        "sync": "Sync each notebook's .py source and .ipynb working copy (Jupytext)",
        "notebook": "Open the notebooks in JupyterLab, creating any working copy that is missing",
        "vscode": "Set up VS Code for this checkout (.vscode/settings.json)",
    }
    registry_class: type[ReportRegistry] = ReportRegistry
    kernelspec = KERNELSPEC  # named in a working copy whose source names no kernel
    vscode_settings = VSCODE_SETTINGS
    vscode_extensions = VSCODE_EXTENSIONS

    def parse(self, parser, argv):
        args, extra = parser.parse_known_args(argv)
        if extra and args.run_command != "notebook":  # only JupyterLab takes further arguments
            parser.error(f"unrecognized arguments: {' '.join(extra)}")
        args.jupyter_args = extra
        return args

    def run(self, args: argparse.Namespace) -> int:
        if problem := unusable_tmpdir():
            print(f"error: {problem}", file=sys.stderr)
            return 2
        try:
            return super().run(args)
        except (ValueError, OSError, RuntimeError, KeyError, TypeError, subprocess.CalledProcessError) as error:
            print(f"{type(error).__name__}: {error}", file=sys.stderr)
            return 2

    def configure_root(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("--project-root", type=Path, default=Path.cwd(),
                            help="Project root (default: the current directory)")

    def configure_reports(self, parser: argparse.ArgumentParser) -> None:
        self.configure_root(parser)
        parser.add_argument("--config", default="config/reports.toml",
                            help="Report config, relative to the project root (default: config/reports.toml)")
        parser.add_argument("--report", help="Only this report (default: every configured report)")

    def report_sources(self, root: Path, config: str, report: str | None) -> list[Path]:
        """The notebook sources of one report, or of every report (a notebook two reports share is listed once)."""
        registry = self.registry_class(root, config)
        reports = [registry.report(report)] if report else registry.reports()
        return list(dict.fromkeys(root / entry.source for entry in reports))

    def materialize(self, source: Path, destination: Path) -> None:
        materialize(source, destination, self.kernelspec)

    # -- materialize -----------------------------------------------------------------------------

    def configure_materialize(self, parser):
        self.configure_reports(parser)
        parser.add_argument("--destination", type=Path, help="Default: beside the report's source, as .ipynb")

    def run_materialize(self, args) -> int:
        """Asked for one report, an existing copy is an error; asked for all, it is kept."""
        root = args.project_root.resolve()
        if args.destination is not None and args.report is None and len(self.report_sources(root, args.config, None)) > 1:
            raise ValueError("--destination names one notebook: add --report")
        for source in self.report_sources(root, args.config, args.report):
            target = root / args.destination if args.destination else source.with_suffix(".ipynb")
            if args.report is None and target.exists():
                print(f"Kept {target}")
                continue
            self.materialize(source, target)
            print(target)
        return 0

    # -- sync ------------------------------------------------------------------------------------

    def configure_sync(self, parser):
        self.configure_reports(parser)

    def run_sync(self, args) -> int:
        root = args.project_root.resolve()
        for source in self.report_sources(root, args.config, args.report):
            subprocess.run([sys.executable, "-m", "jupytext", "--sync", str(source)], cwd=root, check=True)
        return 0

    # -- notebook --------------------------------------------------------------------------------

    def configure_notebook(self, parser):
        self.configure_reports(parser)

    def run_notebook(self, args) -> int:
        root = args.project_root.resolve()
        notebooks = []
        for source in self.report_sources(root, args.config, args.report):
            target = source.with_suffix(".ipynb")
            if not target.exists():
                self.materialize(source, target)
            notebooks.append(str(target))
        subprocess.run([sys.executable, "-m", "jupyter", "lab", *notebooks, *args.jupyter_args], cwd=root, check=True)
        return 0

    # -- vscode ----------------------------------------------------------------------------------

    def configure_vscode(self, parser):
        self.configure_root(parser)

    def run_vscode(self, args) -> int:
        write_settings(args.project_root.resolve(), self.vscode_settings, self.vscode_extensions)
        return 0
