"""The report registry: what reports a project has, and the parameters each runs with.

Subclass `ReportRegistry` to change where the registry comes from or what a report is. A subclass
sets `report_class` to its own `Report` subclass to add fields or change the files a report writes.
"""
import ast
from dataclasses import dataclass, field
from pathlib import Path
import tomllib

from .paths import location_path, relative_path, safe_name
from .worktree import location_base

RESERVED = frozenset({"PROJECT_ROOT", "INPUT_ROOT", "OUTPUT_ROOT", "TEMPLATE_NOTEBOOK_PATH", "REPORT_CONFIG", "REPORT_ID",
                      "AUTOMATED_RUN"})  # AUTOMATED_RUN is injected as True by execute and snapshot runs


@dataclass(frozen=True)
class Report:
    id: str
    source: str
    slug: str
    title: str
    input_root: str
    required_templates: list[str]
    guide_sections: list[str] = field(default_factory=list)
    parameters: dict = field(default_factory=dict)  # this report's differences from the notebook's defaults
    output_root: str = "exports"  # report outputs go to <output_root>/<report id>/

    @property
    def report_files(self) -> list[str]:
        """The files every run of the report writes whatever its contents: the report, and the guide when it has one.

        Figures and tables are not listed anywhere: each is written where the notebook renders it.
        """
        files = [f"{self.slug}.md", f"{self.slug}.docx"]
        if self.guide_sections:
            files += [f"{self.slug}-data-and-methods.md", f"{self.slug}-data-and-methods.docx"]
        return files


class ReportRegistry:
    """The reports in a project's registry file. All relative paths start at the project root."""

    report_class: type[Report] = Report
    reserved_parameters = RESERVED  # names the run supplies, so a report cannot set them
    # Earlier registries (a past run's saved copy included) listed the run's outputs; they are the notebook's now.
    unused_keys: tuple[str, ...] = ("required_artifacts", "required_tables")

    def check_slug(self, slug: str) -> None:
        """Override to allow other report file names."""
        safe_name(slug)

    def __init__(self, root: Path, config: str = "config/reports.toml"):
        self.root = Path(root)
        self.config = str(config)

    def entries(self) -> list[dict]:
        """The registry's raw report tables."""
        with (self.root / self.config).open("rb") as stream:
            entries: list[dict] = tomllib.load(stream)["reports"]
        return entries

    def make_report(self, entry: dict) -> Report:
        """One entry as a checked report. Override to read more keys or check more."""
        report = self.report_class(**{key: value for key, value in entry.items() if key not in self.unused_keys})
        safe_name(report.id)
        self.check_slug(report.slug)
        relative_path(report.source)
        location_path(report.input_root)
        location_path(report.output_root)
        for group in (report.required_templates, report.guide_sections):
            if len(group) != len(set(group)):
                raise ValueError("Duplicate required identifier")
        for value in report.required_templates:
            safe_name(value)
        if self.reserved_parameters.intersection(report.parameters):
            raise ValueError("Report parameters contain reserved runner paths")
        return report

    def reports(self) -> list[Report]:
        """Every report, checked."""
        reports = [self.make_report(entry) for entry in self.entries()]
        if not reports:
            raise ValueError("Configure at least one report")
        if len({r.id for r in reports}) != len(reports) or len({r.slug for r in reports}) != len(reports):
            raise ValueError("Duplicate report ID or output slug")
        return reports

    def report(self, report_id: str) -> Report:
        for report in self.reports():
            if report.id == report_id:
                return report
        raise ValueError(f"Unknown report: {report_id}")

    def output_directory(self, report: Report, output_root: Path | str | None = None) -> Path:
        """Where a report's files and manifest live: ``<output_root>/<report id>/``.

        ``output_root`` defaults to the report's own setting and is relative to the project root
        (to the main checkout's root when it leaves the project, see `location_base`).
        """
        location = output_root or report.output_root
        return (location_base(self.root, location) / location).resolve() / report.id

    def notebook_parameters(self, source: Path) -> dict:
        """Read literal defaults from the notebook's tagged parameters cell (needs Jupytext)."""
        import jupytext  # only reading a notebook needs it

        notebook = jupytext.read(source)
        cells = [cell for cell in notebook.cells
                 if "parameters" in cell.get("metadata", {}).get("tags", [])]
        if len(cells) != 1 or cells[0].cell_type != "code":
            raise ValueError("Notebook must have exactly one code cell tagged 'parameters'")
        values = {}
        for statement in ast.parse(cells[0].source).body:
            if not isinstance(statement, ast.Assign) or len(statement.targets) != 1 or not isinstance(statement.targets[0], ast.Name):
                raise ValueError("Notebook parameter cells may contain only literal assignments")
            try:
                values[statement.targets[0].id] = ast.literal_eval(statement.value)
            except (ValueError, TypeError) as error:
                raise ValueError("Notebook parameter defaults must be literals") from error
        return values

    def effective_parameters(self, report: Report, overrides: dict | None = None) -> dict:
        """The parameters a run of ``report`` uses.

        The notebook's own literal defaults come first, then the report's ``parameters``, then
        ``overrides``. Every name given at either level must be a parameter the notebook has (the
        runner's reserved names are not configurable), so a typo fails here.
        """
        source = self.root / relative_path(report.source)
        defaults = {name: value for name, value in self.notebook_parameters(source).items()
                    if name not in self.reserved_parameters}
        levels = (("The report's parameters", report.parameters),
                  ("Overrides", overrides or {}))  # checked separately so the message says which level is wrong
        for label, values in levels:
            unknown = sorted(set(values) - set(defaults))
            if unknown:
                raise ValueError(f"{label} for {report.id} name parameters the notebook does not have: {', '.join(unknown)}")
        return {**defaults, **report.parameters, **(overrides or {})}
