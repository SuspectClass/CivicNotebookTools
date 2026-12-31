"""Running a report: what ends up in its exports, and what a failed or interrupted run leaves."""
import json
from pathlib import Path

import pytest

from civic_notebook_tools.provenance.input_files import InputFiles
from civic_notebook_tools.provenance.run_manifest import MANIFEST_FILE, RUN, SCHEMA_VERSION, commit_summary, read_manifest
from civic_notebook_tools.runner import runner
from civic_notebook_tools.snapshot import runner as baseline_runner
from runner_project import Adapter, DemoRunner, make_runner_project


@pytest.fixture
def root(tmp_path):
    return make_runner_project(tmp_path / "sample project")


@pytest.fixture
def inputs(root):
    return root / "inputs"


@pytest.fixture(autouse=True)
def _no_publication_lookup(monkeypatch):
    monkeypatch.setattr(runner, "guide_publication", lambda *args: "")


def execute(root, **kwargs):
    return DemoRunner(root).execute("demo", **kwargs)


def clean_exports(root, report_id=None):
    return DemoRunner(root).clean_exports(report_id)


@pytest.fixture
def fake_kernel(monkeypatch):
    """Stand in for the kernel and the notebook's last cell: ``state["files"]`` is what the report writes."""
    state = {"files": {"demo.md": "report"}, "fail": None, "calls": []}

    def run_notebook(source, destination, *, parameters, **kwargs):
        state["calls"].append({"cwd": kwargs.get("cwd"), "parameters": parameters, "progress": kwargs.get("progress_bar"),
                               "language": kwargs.get("language"), "timeout": kwargs.get("execution_timeout")})
        InputFiles(parameters["INPUT_ROOT"], parameters["OUTPUT_ROOT"]).file("a.csv")
        # What Papermill leaves behind, even when a cell fails: the executed notebook and the parameters it was given.
        Path(destination).write_text(json.dumps({"cells": [], "metadata": {"papermill": {"parameters": parameters}}}))
        if state["fail"]:
            raise RuntimeError(state["fail"])

    def export(self, executed, mirror):
        for name, text in state["files"].items():
            target = self.exports_directory(mirror) / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text)

    monkeypatch.setattr(baseline_runner.pm, "execute_notebook", run_notebook)
    monkeypatch.setattr(Adapter, "export_report", export)
    return state


@pytest.fixture
def fake_run(root, inputs, tmp_path, fake_kernel):
    """Run the report with a fake kernel: ``fake_run.state["files"]`` sets what the exporter writes."""
    out = tmp_path / "out"

    def run(**kwargs):
        return execute(root, input_root=inputs, output_root=out, skip_git=True, **kwargs)

    run.state, run.out = fake_kernel, out
    return run


def test_a_run_writes_its_outputs_in_place_with_a_complete_manifest(fake_run, inputs, root):
    fake_run.state["files"] = {"demo.md": "report", "tables/t.tsv": "a\tb\n", "media/p.png": "png"}
    destination = fake_run()
    assert destination == fake_run.out.resolve() / "demo"
    manifest = json.loads((destination / "manifest.json").read_text())
    assert (manifest["schema_version"], manifest["kind"]) == (SCHEMA_VERSION, RUN)
    assert manifest["status"] == "complete" and sorted(manifest["artifacts"]) == ["demo.md", "media/p.png", "tables/t.tsv"]
    assert manifest["git"]["note"] == "skipped (--no-git)"
    assert set(manifest["inputs"]) >= {"a.csv"}
    assert not {"source", "notebooks"} & set(manifest)  # no code hashes, no notebook copies
    assert sorted(p.name for p in destination.iterdir()) == ["demo.md", "manifest.json", "media", "tables"]
    assert fake_run.state["calls"][0]["cwd"] == str(root.resolve())
    assert fake_run.state["calls"][0]["parameters"]["OUTPUT_ROOT"] != str(destination)  # scratch, not the real directory
    assert fake_run.state["calls"][0]["parameters"]["AUTOMATED_RUN"] is True
    assert fake_run.state["calls"][0]["language"] == "python"  # the tracked source need not carry a kernelspec
    assert manifest["environment_matches_lock"] is True and "packages" not in manifest


def test_the_manifest_records_the_settings_the_run_used(fake_run):
    destination = fake_run(parameters={"YEAR": 2024})
    manifest = json.loads((destination / "manifest.json").read_text())
    assert manifest["parameters"]["YEAR"] == 2024  # the declared defaults with the override applied
    assert set(manifest["parameters"]) >= {"YEAR", "REPRODUCE_PUBLICATION"}
    injected = fake_run.state["calls"][0]["parameters"]  # what the notebook was given, reserved names included
    assert injected["YEAR"] == 2024 and injected["REPORT_ID"] == "demo"


def test_the_manifest_holds_what_another_person_needs_to_rerun_it_and_no_absolute_paths(fake_run):
    from civic_notebook_tools.provenance.seal import absolute_paths
    manifest = json.loads((fake_run() / "manifest.json").read_text())
    assert absolute_paths(manifest) == []  # it describes the run, not the machine
    assert {"execution_parameters", "execution", "packages"}.isdisjoint(manifest)
    assert manifest["report_contract"]["id"] == "demo" and manifest["report_config"] == "config/reports.toml"
    assert manifest["lock_sha256"] and manifest["python"] and manifest["platform"] and "pandoc" in manifest
    assert manifest["git"]["note"] == "skipped (--no-git)" and set(manifest["inputs"]) >= {"a.csv"}


def test_a_drifted_environment_stops_the_run_before_it_starts(fake_run, monkeypatch):
    def drifted(root):
        raise RuntimeError("The installed environment does not match poetry.lock (run `poetry sync`)")

    monkeypatch.setattr(runner, "require_locked_environment", drifted)
    with pytest.raises(RuntimeError, match="poetry sync"):
        fake_run()
    assert fake_run.state["calls"] == [] and not fake_run.out.exists()
    destination = fake_run(check_lock=False)  # the explicit opt-out
    assert json.loads((destination / "manifest.json").read_text())["environment_matches_lock"] is None


def test_a_rerun_replaces_its_own_files_and_leaves_other_files_alone(fake_run):
    fake_run.state["files"] = {"demo.md": "one", "media/old.png": "x"}
    destination = fake_run()
    fake_run.state["files"] = {"demo.md": "two", "media/new.png": "y"}
    fake_run()
    assert (destination / "demo.md").read_text() == "two"
    assert not (destination / "media/old.png").exists() and (destination / "media/new.png").exists()
    assert json.loads((destination / "manifest.json").read_text())["status"] == "complete"
    (destination / "notes.txt").write_text("mine")
    fake_run()
    manifest = json.loads((destination / "manifest.json").read_text())
    assert (destination / "notes.txt").read_text() == "mine"
    assert manifest["status"] == "mixed" and "notes.txt" in manifest["mixed_reason"]


def test_a_failed_run_keeps_the_earlier_files_and_marks_the_manifest_failed(fake_run):
    destination = fake_run()
    fake_run.state["fail"] = "cell exploded"
    with pytest.raises(RuntimeError, match="cell exploded"):
        fake_run()
    manifest = json.loads((destination / "manifest.json").read_text())
    assert manifest["status"] == "failed" and manifest["failure"]["message"] == "cell exploded"
    assert (destination / "demo.md").read_text() == "report"  # the earlier run's file
    assert (destination / "failed-run/executed.ipynb").is_file()
    fake_run.state["fail"] = None
    fake_run()
    assert json.loads((destination / "manifest.json").read_text())["status"] == "complete"
    assert not (destination / "failed-run").exists()


def test_a_first_run_that_fails_leaves_a_failed_manifest_and_no_report_files(fake_run):
    fake_run.state["fail"] = "boom"
    with pytest.raises(RuntimeError):
        fake_run()
    destination = fake_run.out.resolve() / "demo"
    assert sorted(p.name for p in destination.iterdir()) == ["failed-run", "manifest.json"]
    assert json.loads((destination / "manifest.json").read_text())["status"] == "failed"


def test_a_figure_written_outside_a_full_run_marks_the_directory_mixed(fake_run):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from civic_notebook_tools.authoring.figures import FigureManager
    destination = fake_run()
    figure, axis = plt.subplots()
    axis.set_title("Figure 1. A title")
    FigureManager(export_dir=destination).render(figure, "plot", alt_text="alt")
    manifest = json.loads((destination / "manifest.json").read_text())
    assert manifest["status"] == "mixed" and "plot.png" in manifest["mixed_reason"]


def test_runs_warn_once_when_the_tree_is_not_clean_or_has_no_git(root, inputs, tmp_path, fake_kernel, monkeypatch, capsys):
    state = {"commit": "a" * 40, "clean": False, "changed_files": ["src/x.py"]}
    monkeypatch.setattr("civic_notebook_tools.snapshot.adapter.read_git_state", lambda root, skip=False: state)
    execute(root, input_root=inputs, output_root=tmp_path / "out")
    assert capsys.readouterr().err.count("unclean working tree (1 changed file(s): src/x.py)") == 1
    state.update(commit=None, clean=None, note="not a Git repository", changed_files=[])
    execute(root, input_root=inputs, output_root=tmp_path / "out")
    assert capsys.readouterr().err.count("no Git revision recorded (not a Git repository)") == 1


def test_the_manifest_records_the_git_state_the_run_started_from(root, inputs, tmp_path, fake_kernel, monkeypatch):
    state = {"commit": "a" * 40, "clean": True, "changed_files": []}
    monkeypatch.setattr("civic_notebook_tools.snapshot.adapter.read_git_state", lambda root, skip=False: dict(state))
    fake_kernel["files"] = {"demo.md": "report"}
    destination = execute(root, input_root=inputs, output_root=tmp_path / "out")
    assert json.loads((destination / "manifest.json").read_text())["git"]["commit"] == "a" * 40


def test_the_manifest_is_never_complete_while_the_files_are_being_replaced(fake_run, monkeypatch):
    destination = fake_run()
    real_publish, seen = runner.publish_files, {}

    def watching(produced_dir, destination, previous):
        manifest = json.loads((destination / "manifest.json").read_text())
        seen.update(status=manifest["status"], failure=manifest["failure"]["error_type"])
        return real_publish(produced_dir, destination, previous)

    monkeypatch.setattr(runner, "publish_files", watching)
    fake_run()
    assert seen == {"status": "failed", "failure": "PublishNotFinished"}
    assert json.loads((destination / "manifest.json").read_text())["status"] == "complete"


def test_a_failure_or_a_kill_while_publishing_leaves_a_failed_manifest(fake_run, monkeypatch):
    destination = fake_run()

    def partway(produced_dir, destination, previous):
        (destination / "demo.md").write_text("half written")
        raise OSError("disk full")

    monkeypatch.setattr(runner, "publish_files", partway)
    with pytest.raises(OSError, match="disk full"):
        fake_run()
    manifest = json.loads((destination / "manifest.json").read_text())
    assert manifest["status"] == "failed" and manifest["failure"]["message"] == "disk full"

    def interrupted(produced_dir, destination, previous):
        raise KeyboardInterrupt  # not an Exception: nothing after it, such as a handler, runs

    fake_run.state["files"] = {"demo.md": "newer"}
    monkeypatch.setattr(runner, "publish_files", interrupted)
    with pytest.raises(KeyboardInterrupt):
        fake_run()
    manifest = json.loads((destination / "manifest.json").read_text())
    assert manifest["status"] == "failed" and manifest["failure"]["error_type"] == "PublishNotFinished"


def test_a_manifest_is_not_written_over_files_that_do_not_match_it(fake_run, monkeypatch):
    destination = fake_run()
    real_publish = runner.publish_files

    def publish_then_corrupt(produced_dir, destination, previous):
        produced = real_publish(produced_dir, destination, previous)
        (destination / "demo.md").write_text("changed after it was copied")  # e.g. a notebook cell
        return produced

    monkeypatch.setattr(runner, "publish_files", publish_then_corrupt)
    with pytest.raises(ValueError, match="do not match the run.s manifest.*changed since it was hashed"):
        fake_run()
    assert json.loads((destination / "manifest.json").read_text())["status"] == "failed"


def test_a_run_is_given_the_publication_the_guide_points_at_and_records_it(fake_run, monkeypatch):
    looked_for = []
    monkeypatch.setattr(runner, "guide_publication", lambda config, root, report_id: looked_for.append(report_id) or "1AbC")
    fake_run()
    assert looked_for == ["demo"]
    assert fake_run.state["calls"][-1]["parameters"]["REPRODUCE_PUBLICATION"] == "1AbC"
    assert read_manifest(fake_run.out / "demo")["parameters"]["REPRODUCE_PUBLICATION"] == "1AbC"


def test_unknown_parameter_is_an_error(root):
    with pytest.raises(ValueError, match="the notebook does not have"):
        execute(root, parameters={"TYPO": 42})


def test_output_cannot_overlap_inputs(root, inputs):
    with pytest.raises(ValueError, match="must not contain each other"):
        execute(root, input_root=inputs, output_root=inputs / "exports")


def test_clean_exports_removes_only_the_report_directories(root, tmp_path):
    config = (root / "config/reports.toml").read_text()
    reports = config.split("[locations")[0]
    (tmp_path / "config").mkdir()
    (tmp_path / "config/reports.toml").write_text(reports + "\n" + reports.replace("demo", "other"))
    for name in ("demo", "other", "keep"):
        (tmp_path / "exports" / name).mkdir(parents=True)
        (tmp_path / "exports" / name / "f.txt").write_text(name)
    assert clean_exports(tmp_path, report_id="other") == [tmp_path.resolve() / "exports/other"]
    assert not (tmp_path / "exports/other").exists() and (tmp_path / "exports/demo").exists()
    assert clean_exports(tmp_path) == [tmp_path.resolve() / "exports/demo"]
    assert (tmp_path / "exports/keep/f.txt").read_text() == "keep"  # not a configured report
    assert clean_exports(tmp_path) == []
    with pytest.raises(ValueError, match="Unknown report"):
        clean_exports(tmp_path, report_id="nope")


def test_a_cell_gets_the_time_asked_for_else_the_configs_else_the_projects(fake_run, root, monkeypatch):
    fake_run()
    monkeypatch.setattr(Adapter, "timeout", 60)  # the project's default
    fake_run()
    config = root / "config" / "reports.toml"
    config.write_text(config.read_text() + "[snapshot]\ntimeout = 90\n")
    fake_run()
    fake_run(timeout=30)
    assert [call["timeout"] for call in fake_run.state["calls"]] == [120, 60, 90, 30]
    with pytest.raises(ValueError, match="timeout"):
        fake_run(timeout=0)


@pytest.mark.parametrize("cell, message", [
    ('REPORT_ID = "other"', "REPORT_ID is 'other', expected one of 'demo'"),
    ('TEMPLATE_NOTEBOOK_PATH = "notebooks/other.ipynb"', "expected 'notebooks/demo.ipynb'"),
    ('OUTPUT_ROOT = "exports/other"', "expected 'exports/demo'"),
    ('OUTPUT_ROOT = None\nTEMPLATE_NOTEBOOK_PATH = None', None),
])
def test_a_copied_notebook_with_another_reports_defaults_is_refused(root, cell, message):
    (root / "notebooks" / "demo.py").write_text(f'# %% tags=["parameters"]\n{cell}\n')
    runner_ = DemoRunner(root)
    report = runner_.registry().report("demo")
    if message is None:
        runner_.check_notebook(report)
        return
    with pytest.raises(ValueError, match=message):
        runner_.check_notebook(report)


def test_a_runs_commit_and_whether_the_tree_was_clean_are_summarised(tmp_path):
    (tmp_path / MANIFEST_FILE).write_text('{"git": {"commit": "b7e47ac1234", "clean": true}}')
    assert commit_summary(tmp_path) == "b7e47ac (clean)"
    (tmp_path / MANIFEST_FILE).write_text('{"git": {"commit": "b7e47ac1234", "clean": false}}')
    assert commit_summary(tmp_path) == "b7e47ac (unclean)"
    (tmp_path / MANIFEST_FILE).write_text("{}")
    assert commit_summary(tmp_path) is None
