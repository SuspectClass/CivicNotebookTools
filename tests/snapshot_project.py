"""What a project adds to the snapshot module, as small as the tests can make it."""
from dataclasses import dataclass, field
from pathlib import Path

from civic_notebook_tools.project.registry import Report, ReportRegistry
from civic_notebook_tools.snapshot.adapter import RegistrySnapshotAdapter


@dataclass(frozen=True, kw_only=True)
class ExampleReport(Report):
    slug: str
    required_templates: list[str] = field(default_factory=list)
    input_sources: str | None = None

    @property
    def report_files(self) -> list[str]:
        return [f"{self.slug}.md", f"{self.slug}.docx"]


class ExampleRegistry(ReportRegistry):
    report_class = ExampleReport


class SnapshotAdapter(RegistrySnapshotAdapter):
    registry_class = ExampleRegistry


def load_reports(root: Path):
    return ExampleRegistry(root).reports()


def effective_parameters(root: Path, report):
    return ExampleRegistry(root).effective_parameters(report)
