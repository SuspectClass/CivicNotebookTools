"""The report registry: what reports a project has, and the parameters each runs with.

Subclass `ReportRegistry` to change where the registry comes from or what a report is. A subclass
sets `report_class` to its own `Report` subclass to add fields and name the files a report writes.
`Report` holds only what the registry and the provenance modules need.
"""
import ast
from dataclasses import dataclass, field
from pathlib import Path
import tomllib

from .paths import location_path, relative_path, safe_name
from .worktree import location_base

RESERVED = frozenset({"PROJECT_ROOT", "INPUT_ROOT", "OUTPUT_ROOT", "TEMPLATE_NOTEBOOK_PATH", "REPORT_CONFIG", "REPORT_ID",
                      "AUTOMATED_RUN"})  # AUTOMATED_RUN is injected as True by execute and snapshot runs


def report_entries(config: dict) -> list[dict]:
    """The report definitions in a parsed registry, each with its `id`.

    A report is a table named by its id, `[reports.<id>]`, which is how `[locations.<name>]` is written. The
    earlier form, a `[[reports]]` list whose entries hold an `id`, is still read: a capture saves a copy of the
    file as it was then, and `verify` and `compare` rebuild it.
    """
    reports = config["reports"]
    if isinstance(reports, list):
        return reports
    entries = []
    for name, table in reports.items():
        if table.get("id", name) != name:
            raise ValueError(f"Report {name!r} has a different id: {table['id']!r}")
        entries.append({**table, "id": name})
    return entries


@dataclass(frozen=True)
class Report:
    id: str
    source: str
    title: str
    input_root: str
    parameters: dict = field(default_factory=dict)  # this report's differences from the notebook's defaults
    output_root: str = "exports"  # report outputs go to <output_root>/<report id>/

    @property
    def report_files(self) -> list[str]:
        """The files every run of the report writes whatever its contents. A subclass names them."""
        return []


class ReportRegistry:
    """The reports in a project's registry file. All relative paths start at the project root."""

    report_class: type[Report] = Report
    reserved_parameters = RESERVED  # names the run supplies, so a report cannot set them
    unused_keys: tuple[str, ...] = ()  # keys an entry may hold that are ignored, such as retired ones

    def __init__(self, root: Path, config: str = "config/reports.toml"):
        self.root = Path(root)
        self.config = str(config)

    def entries(self) -> list[dict]:
        """The registry's raw report tables, each with its `id` (see `report_entries`)."""
        with (self.root / self.config).open("rb") as stream:
            data = tomllib.load(stream)
        return report_entries(data) if "reports" in data else []  # `check_reports` says there are none

    def make_report(self, entry: dict) -> Report:
        """One entry as a checked report. Override, calling ``super()``, to check a subclass's fields."""
        report = self.report_class(**{key: value for key, value in entry.items() if key not in self.unused_keys})
        safe_name(report.id)
        relative_path(report.source)
        location_path(report.input_root)
        location_path(report.output_root)
        if self.reserved_parameters.intersection(report.parameters):
            raise ValueError("Report parameters contain reserved runner paths")
        return report

    def reports(self) -> list[Report]:
        """Every report, checked."""
        reports = [self.make_report(entry) for entry in self.entries()]
        self.check_reports(reports)
        return reports

    def check_reports(self, reports: list[Report]) -> None:
        """Checks across the whole registry. Override, calling ``super()``, to add more."""
        if not reports:
            raise ValueError("Configure at least one report")
        if len({report.id for report in reports}) != len(reports):
            raise ValueError("Duplicate report ID")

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
                raise ValueError(f"Notebook parameter defaults must be literals: {statement.targets[0].id}") from error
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
