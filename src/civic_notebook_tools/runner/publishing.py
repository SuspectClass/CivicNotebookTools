"""The publishing project whose reports are run by the shared runner."""
from pathlib import Path

from ..storage.publishing_project import PublishingProject
from .runner import Runner


class RunnerPublishingProject(PublishingProject):
    """`reproduce` and `build-and-publish` run reports through `runner`.

    A project with its own `Runner` subclass sets `runner_class`, or overrides `runner` to import it there, if a
    notebook imports the module that holds the publishing project and should not load it."""

    runner_class: type[Runner] = Runner

    def runner(self) -> Runner:
        return self.runner_class(self.code_root, self.config)

    def run_report(self, report_id: str, *, input_root: Path | None = None, output_root: Path | None = None,
                   parameters: dict | None = None) -> Path:
        return self.runner().execute(report_id, input_root=input_root, output_root=output_root, parameters=parameters)
