"""The publishing project whose reports are run by the shared runner.

The runner is imported only when a report is run: a notebook imports a project's publishing module, and
needs no runner."""
from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING

from ..storage.publishing_project import PublishingProject

if TYPE_CHECKING:  # only for the annotation
    from .runner import Runner


class RunnerPublishingProject(PublishingProject):
    """`reproduce` and `build-and-publish` run reports through `runner`.

    A project with its own `Runner` subclass overrides `runner`."""

    def runner(self) -> Runner:
        from .runner import Runner

        return Runner(self.code_root, self.config)

    def run_report(self, report_id: str, *, input_root: Path | None = None, output_root: Path | None = None,
                   parameters: dict | None = None) -> Path:
        return self.runner().execute(report_id, input_root=input_root, output_root=output_root, parameters=parameters)
