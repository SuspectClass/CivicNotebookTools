"""Run a report in a scratch directory, then publish its sealed exports."""
from datetime import datetime, timezone
import shutil
import sys
import tempfile
from pathlib import Path

from ..project.paths import relative_path
from ..project.registry import Report, ReportRegistry
from ..project.worktree import location_base
from ..provenance.lockcheck import require_locked_environment
from ..provenance.run_manifest import FAILED, FAILED_DIR, MANIFEST_FILE, MIXED, RUN, SCHEMA_VERSION, publish_files, read_manifest, write_manifest
from ..provenance.seal import FolderDifferences, PublishNotFinished, compare_folder, new_run_id
from ..snapshot.adapter import RegistrySnapshotAdapter
from ..storage.guide import PARAMETER, guide_publication


def output_allowed_inside(project_root: Path, inputs: Path, destination: Path, configured: Path) -> bool:
    """Whether a destination that lies inside the input root is still acceptable.

    A project may sit inside the folder that holds its inputs (``input_root = ".."``, say) and write beside
    them. When the input root is a strict ancestor of the project, a destination inside it is allowed if it is
    inside the report's configured output location (``configured``, the registry's ``output_root``) or inside
    the project folder. A project that is its own input root, an input root elsewhere, and every other folder
    inside the input root stay protected. A destination that contains the input root is refused by the caller.
    """
    root = project_root.resolve()
    if inputs == root or not root.is_relative_to(inputs):
        return False
    inside_configured = configured != inputs and destination.is_relative_to(configured)  # not the whole input root
    return inside_configured or destination.is_relative_to(root)


class Runner:
    """How one project's reports are run. A project sets `adapter_class` and overrides what differs.

    A report runs through its snapshot adapter, so a single run and a snapshot capture go one way.
    """

    adapter_class: type[RegistrySnapshotAdapter] = RegistrySnapshotAdapter

    def __init__(self, root: Path, config: str = "config/reports.toml"):
        self.root = Path(root).resolve()
        self.config = str(config)

    # -- the reports -----------------------------------------------------------------------------

    def registry(self) -> ReportRegistry:
        return self.adapter_class.registry_class(self.root, self.config)

    def report_ids(self) -> list[str]:
        return [report.id for report in self.registry().reports()]

    def output_directory(self, report: Report, output_root: Path | None = None) -> Path:
        """Where the report's files and manifest go: ``<output_root>/<report id>/``."""
        return self.registry().output_directory(report, output_root)

    # -- what is checked and set up before a run -------------------------------------------------

    def preflight(self, *, check_lock: bool = True) -> None:
        """Refuse a run that cannot succeed, before anything is read or created."""
        if check_lock:
            require_locked_environment(self.root)  # fail before a long run

    def check_notebook(self, report: Report) -> None:
        """Refuse a notebook whose own defaults point at another report, as a copied notebook's do until edited.

        An automated run supplies these, but an interactive one uses them: it would read another notebook's text and
        write into another report's exports. A default of None is one the notebook leaves to the run, so it is not
        checked.
        """
        registry = self.registry()
        defaults = registry.notebook_parameters(self.root / report.source)
        sharing = {entry.id: entry for entry in registry.reports() if entry.source == report.source}
        problems = []
        named = defaults.get("REPORT_ID")
        if "REPORT_ID" in defaults and named not in sharing:
            problems.append(f"REPORT_ID is {named!r}, expected one of {', '.join(map(repr, sharing))}")
        expected = Path(report.source).with_suffix(".ipynb").as_posix()
        if defaults.get("TEMPLATE_NOTEBOOK_PATH") not in (None, expected):
            problems.append(f"TEMPLATE_NOTEBOOK_PATH is {defaults['TEMPLATE_NOTEBOOK_PATH']!r}, expected {expected!r}")
        if defaults.get("OUTPUT_ROOT") is not None:
            owners = [sharing[named]] if named in sharing else list(sharing.values())
            value = defaults["OUTPUT_ROOT"]
            written = (location_base(self.root, value) / value).resolve()
            if written not in [self.output_directory(entry).resolve() for entry in owners]:
                folder = self.output_directory(owners[0])
                shown = folder.relative_to(self.root).as_posix() if folder.is_relative_to(self.root) else str(folder)
                problems.append(f"OUTPUT_ROOT is {value!r}, expected {shown!r}")
        if problems:
            raise ValueError(f"The parameters cell of {report.source} does not match {self.config}: " + "; ".join(problems))

    def run_overrides(self, report: Report, parameters: dict | None) -> dict | None:
        """The parameters to run with, over the report's own: those given, and the guide's publication if the
        notebook takes one and none was given."""
        source = self.root / relative_path(report.source)
        if PARAMETER in self.registry().notebook_parameters(source) and PARAMETER not in (parameters or {}):
            # What the guide tells readers to reproduce, found now so that a missing address stops the run before it
            # starts. A rerun is given the one its original run recorded (see `reproduce`), so it never looks.
            parameters = {**(parameters or {}), PARAMETER: guide_publication(self.root / self.config, self.root, report.id)}
        return parameters

    def kernel_name(self, adapter: RegistrySnapshotAdapter) -> str:
        """The kernel the run uses; by default the one the adapter writes for itself."""
        return str(adapter.default_kernel_name)

    def check_run(self, adapter: RegistrySnapshotAdapter, label: str, exports: Path) -> None:
        """Check what a run made before it replaces anything; raise to fail the run."""

    # -- running ---------------------------------------------------------------------------------

    def execute(self, report_id: str, *, input_root: Path | None = None, output_root: Path | None = None,
                parameters: dict | None = None, timeout: int | None = None, skip_git: bool = False,
                check_lock: bool = True) -> Path:
        """Run one report and write its outputs to ``<output_root>/<report id>/``.

        The report runs in a scratch directory through `BaselineRunner.execute_run`, the code a
        snapshot capture uses, which also seals its exports with a manifest. Only when the run has
        succeeded are its files copied into the output directory (replacing this report's earlier
        files in place) and the manifest copied in last. ``manifest.json`` there records the run
        (parameters, Git state, input hashes, tool versions, produced files) and its status:
        ``complete`` when the directory holds exactly this run's files, ``mixed`` when it also holds
        other files, ``failed`` when the run failed or was interrupted while replacing files (the
        files are then from an earlier run, or part old and part new).
        Provenance describes the state the run started from; nothing re-checks it afterwards.
        Unless ``check_lock`` is false, the run refuses to start when the installed packages
        differ from ``poetry.lock``. Without ``timeout``, a cell may run for the adapter's `timeout`, which is
        ``[snapshot] timeout`` in the config, else the adapter class's own.
        """
        root, config = self.root, self.config
        self.preflight(check_lock=check_lock)
        report = self.registry().report(report_id)
        self.check_notebook(report)
        location = input_root or report.input_root
        inputs = (location_base(root, location) / location).resolve()
        destination = self.output_directory(report, output_root)
        if timeout is not None and timeout <= 0:
            raise ValueError("Cell timeout must be positive")
        if inputs.is_relative_to(destination) or (destination.is_relative_to(inputs) and not output_allowed_inside(
                root, inputs, destination, self.output_directory(report).parent)):
            raise ValueError("Output directory and input directory must not contain each other")
        if not (root / config).resolve().is_relative_to(root):
            raise ValueError("Report config must be inside the project root")
        adapter = self.adapter_class(root, config, report_id)
        adapter.configure_input_dir(inputs)
        adapter.skip_git, adapter.check_lock = skip_git, check_lock
        if timeout is not None:  # else the adapter's: the [snapshot] timeout, else the project's default
            adapter.timeout = timeout
        adapter.log_output = False  # a single run reports progress, not the notebook's printed output
        label = f"{report.id}/default"
        report = adapter.members[label][0]
        overrides = self.run_overrides(report, parameters)
        adapter.members[label] = (report, adapter.make_registry().effective_parameters(report, overrides))
        adapter.git_at_start()  # the state the run starts from, read (and warned about) once, now
        run_id = new_run_id()
        previous = read_manifest(destination)
        with tempfile.TemporaryDirectory(prefix="notebook-run-") as scratch_name:
            scratch = Path(scratch_name)
            executed = scratch / f"{label}-executed" / adapter.notebook_name_for(report)
            publishing = False
            try:
                adapter.prepare_kernel(scratch / "jupyter")
                ran = adapter.execute_run(label, self.kernel_name(adapter), scratch)
                self.check_run(adapter, label, ran.exports)
                manifest = read_manifest(ran.exports)
                if manifest is None:
                    raise RuntimeError("The run did not seal its exports (no manifest.json)")
                (ran.exports / MANIFEST_FILE).unlink()  # it is copied last, below
                # From here the files change. Until the new manifest replaces it, the manifest must not
                # say complete over them, and this marker also covers an interrupt or a kill.
                destination.mkdir(parents=True, exist_ok=True)
                write_manifest(destination, {**(previous or {"schema_version": SCHEMA_VERSION, "kind": RUN}), "status": FAILED,
                                             "failure": _failure(run_id, PublishNotFinished(
                                                 "a run was replacing the files and did not finish; "
                                                 "they may be part old, part new"))})
                publishing = True
                publish_files(ran.exports, destination, previous)
                found = compare_folder(destination, manifest)
                if found.missing or found.changed:  # what was just copied must be what the manifest lists
                    raise ValueError("The published files do not match the run's manifest: " + "; ".join(
                        FolderDifferences(found.missing, [], found.changed).problems()[:10]))
                if found.unlisted:  # the folder holds files this run did not produce, so it is not one run's output
                    manifest.update(status=MIXED, mixed_reason=f"files this run did not produce: {', '.join(found.unlisted)}")
                write_manifest(destination, manifest)
            except Exception as error:
                _record_failure(destination, previous, run_id, error, executed)
                if publishing:
                    print("Run failed while replacing the exports: they may be part old, part new, and their "
                          f"manifest is marked failed. Run again. Details in {destination / FAILED_DIR}", file=sys.stderr)
                else:
                    print(f"Run failed; the earlier exports are unchanged. Details in {destination / FAILED_DIR}",
                          file=sys.stderr)
                raise
        return destination

    def clean_exports(self, report_id: str | None = None) -> list[Path]:
        """Delete the output directories of every configured report (or just ``report_id``).

        Only ``<output_root>/<report id>/`` is removed, never the output root itself, so a
        shared exports directory keeps other projects' files.
        """
        reports = self.registry().reports()
        if report_id is not None and report_id not in {r.id for r in reports}:
            raise ValueError(f"Unknown report: {report_id}")
        removed = []
        for report in reports:
            directory = self.output_directory(report)
            if (report_id in (None, report.id)) and directory.is_dir():
                shutil.rmtree(directory)
                removed.append(directory)
        return removed


def _failure(run_id: str, error: BaseException) -> dict:
    return {"run_id": run_id, "error_type": type(error).__name__, "message": str(error),
            "at": datetime.now(timezone.utc).isoformat()}


def _record_failure(destination: Path, previous: dict | None, run_id: str, error: Exception, executed: Path) -> None:
    """Keep what is needed to diagnose a failed run without touching the earlier files."""
    destination.mkdir(parents=True, exist_ok=True)
    failed = destination / FAILED_DIR
    shutil.rmtree(failed, ignore_errors=True)
    failed.mkdir()
    if executed.is_file():  # papermill writes it even when a cell fails
        shutil.copyfile(executed, failed / "executed.ipynb")
    # A failed run changes nothing else: its manifest is the earlier run's, marked failed.
    write_manifest(destination, {**(previous or {"schema_version": SCHEMA_VERSION, "kind": RUN}), "status": FAILED,
                                 "failure": _failure(run_id, error)})
