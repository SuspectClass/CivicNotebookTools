"""What a project adds to the storage module, as small as the tests can make it."""
from dataclasses import dataclass, field

from civic_notebook_tools.project.registry import Report, ReportRegistry
from civic_notebook_tools.storage.cli import PublicationCommands
from civic_notebook_tools.storage.data_cli import DataCommands
from civic_notebook_tools.storage.publishing_project import PublishingProject

CONFIG = """
[reports.demo]
source = "notebooks/demo.py"
slug = "demo"
title = "Demo"
input_root = "../data"
required_templates = []
"""
LABEL = "demo/default"  # what the snapshot code calls a report's one run
REPOSITORY = "example/notebook"


@dataclass(frozen=True, kw_only=True)
class ExampleReport(Report):
    slug: str
    required_templates: list[str] = field(default_factory=list)
    input_sources: str | None = None
    guide_location: str | None = None


class Registry(ReportRegistry):
    report_class = ExampleReport


class Project(PublishingProject):
    registry_class = Registry
    repository = REPOSITORY


PROJECT = Project()
publications = PublicationCommands(PROJECT).main
data = DataCommands(PROJECT).main
