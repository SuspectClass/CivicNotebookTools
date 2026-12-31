"""What the publishing commands need to know about a project, in one object.

    class Project(PublishingProject):
        registry_class = Registry          # the project's ReportRegistry subclass
        repository = "owner/name"          # on GitHub, with scripts/bootstrap.sh

    PROJECT = Project()
    COMMANDS = CommandLine([PublicationCommands(PROJECT), DataCommands(PROJECT)])

A command learns where the project is from `--project-root` and `--config`, so it asks `at` for a
copy bound to them before using `code_root`, `data_root` or the methods that need them.
"""
from __future__ import annotations

import copy
import os
from pathlib import Path
from typing import Self

from ..project.registry import Report, ReportRegistry
from ..project.worktree import location_base
from . import guide
from .publication import GENERATOR


class PublishingProject:
    """A project as its report registry describes it. Override to change any answer."""

    registry_class: type[ReportRegistry] = ReportRegistry
    repository: str = ""  # `owner/name` on GitHub; without one, a push prints no line to reproduce it from nothing
    generator: str = GENERATOR  # recorded in each publication.json
    code_root: Path  # holds the config and notebooks (set by `at`)
    data_root: Path  # inputs and outputs are measured from it (set by `at`)
    config: str

    def __init__(self, repository: str | None = None):
        if repository is not None:
            self.repository = repository

    def at(self, root: Path, config: str | Path = "config/reports.toml") -> Self:
        """This project at `root`, reading `config` (relative to it)."""
        bound = copy.copy(self)
        bound.code_root = bound.data_root = Path(root).resolve()
        bound.config = str(config)
        return bound

    @property
    def config_path(self) -> Path:
        return self.code_root / self.config

    def reports(self) -> list[Report]:
        return self.registry_class(self.code_root, self.config).reports()

    def data_directory(self, report: Report) -> Path:
        """The folder the report's input files are under."""
        # Normalized, not resolved: "../data" stays a sibling of the project.
        return Path(os.path.normpath(location_base(self.data_root, report.input_root) / report.input_root))

    def output_folder(self, report: Report, output_root: Path | None = None) -> Path:
        """The folder a run of the report seals its exports into: its own, or `<output_root>/<report id>`."""
        return self.registry_class(self.data_root, self.config).output_directory(report, output_root)

    def run_report(self, report_id: str, *, input_root: Path | None = None, output_root: Path | None = None,
                   parameters: dict | None = None) -> Path:
        """Run the report as a sealed run and return the exports folder it made, resolved. Raise if it fails.

        The run writes `output_folder(report, output_root)`: without `output_root` it replaces the report's own
        exports, as `poe execute` does. `input_root` is read instead of the report's data
        folder, and `parameters` are those of the run being repeated. `reproduce` and `build-and-publish` need
        this; `runner.publishing.RunnerPublishingProject` implements it with the shared runner.

        `build-and-publish` deletes nothing first, so the run that replaces the report's exports must do so only
        when it succeeds: leave a failed run's folder marked failed (it cannot then be published), remove the
        files the earlier run made and this one did not, and keep files no run made, marking the folder mixed
        (`provenance.run_manifest.publish_files` does the removing and keeping)."""
        raise NotImplementedError("This project's PublishingProject does not say how to run a report (run_report)")

    def reproduce_section(self, publication: str, ref: str) -> str:
        """The guide's section for a notebook to write (see `guide.reproduce_section`)."""
        return guide.reproduce_section(publication, ref, repository=self.repository)
