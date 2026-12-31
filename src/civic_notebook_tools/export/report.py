"""A report written as Markdown and Word files, and the registry that reads one.

The exporter reads these fields. A project subclasses `DocumentReport` to add its own and sets it as
the `report_class` of its `DocumentReportRegistry` subclass.
"""
from dataclasses import dataclass, field
from typing import cast

from ..project.paths import safe_name
from ..project.registry import Report, ReportRegistry


@dataclass(frozen=True, kw_only=True)
class DocumentReport(Report):
    """A report's Markdown and Word files, and optionally a data and methods guide."""

    slug: str  # the report's file name
    required_templates: list[str]
    guide_sections: list[str] = field(default_factory=list)

    @property
    def report_files(self) -> list[str]:
        """The files every run of the report writes whatever its contents: the report, and the guide when it has one.

        Figures and tables are not listed anywhere: each is written where the notebook renders it.
        """
        files = [f"{self.slug}.md", f"{self.slug}.docx"]
        if self.guide_sections:
            files += [f"{self.slug}-data-and-methods.md", f"{self.slug}-data-and-methods.docx"]
        return files


class DocumentReportRegistry(ReportRegistry):
    """A registry of `DocumentReport`s, each with its own file name."""

    report_class: type[Report] = DocumentReport

    def check_slug(self, slug: str) -> None:
        """Override to allow other report file names."""
        safe_name(slug)

    def make_report(self, entry: dict) -> DocumentReport:
        report = cast(DocumentReport, super().make_report(entry))
        self.check_slug(report.slug)
        for group in (report.required_templates, report.guide_sections):
            if len(group) != len(set(group)):
                raise ValueError("Duplicate required identifier")
        for value in report.required_templates:
            safe_name(value)
        return report

    def check_reports(self, reports: list[Report]) -> None:
        super().check_reports(reports)
        if len({cast(DocumentReport, report).slug for report in reports}) != len(reports):
            raise ValueError("Duplicate report output slug")
