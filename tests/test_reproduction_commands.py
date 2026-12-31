"""The reproduction commands: what a person types, and a publication made and reproduced for real."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from civic_notebook_tools.commands.command_line import CommandLine
from civic_notebook_tools.commands.describe import describe
from civic_notebook_tools.provenance.run_manifest import (FAILED, MANIFEST_FILE, MIXED, publish_files, read_manifest,
                                                          write_manifest)
from civic_notebook_tools.provenance.seal import compare_folder
from civic_notebook_tools.reproduction import publish_cli, reproduce
from civic_notebook_tools.storage.locations import Location, not_ready
from civic_notebook_tools.storage.publishing_project import PublishingProject
from reproduction_project import CONFIG, PROJECT, Reproduction
from test_compare import manifest
from test_storage_publication import make_folder

EXPECTED = Path(__file__).parent / "expected_output" / "reproduction_commands.txt"


def command_line():
    return CommandLine([Reproduction(PROJECT)], prog="tool")


def test_the_commands_and_options_are_the_expected_ones():
    assert describe(command_line().parser(), "tool") == EXPECTED.read_text()


@pytest.mark.parametrize("command, usage", [
    ("compare-exports", "usage: compare-exports [-h] "),
    ("reproduce", "usage: reproduce run [-h] "),
    ("checkout-run", "usage: reproduce checkout [-h] baseline"),
    ("build-and-publish", "usage: build-and-publish [-h] "),
    ("reproduce-published", "usage: reproduce-published [-h] "),
])
def test_a_command_run_on_its_own_keeps_its_usage_line(command, usage, capsys):
    with pytest.raises(SystemExit):
        command_line().run_group(command, ["--help"])
    out = capsys.readouterr().out
    assert out.startswith(usage)
    if command in ("reproduce", "checkout-run"):
        assert "--project-root" not in out


def test_the_assembled_command_line_runs_a_command(tmp_path, capsys):
    (tmp_path / "plain").mkdir()
    assert command_line().main(["checkout-run", str(tmp_path / "plain")]) == 2
    assert "Not a sealed exports folder" in capsys.readouterr().err


def test_two_groups_cannot_add_the_same_command():
    class Other(Reproduction):
        name = "other"

    with pytest.raises(ValueError, match="same command"):
        CommandLine([Reproduction(PROJECT), Other(PROJECT)])


def test_an_unusable_tmpdir_is_refused(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("TMPDIR", str(tmp_path / "missing"))
    assert command_line().main(["compare-exports", str(tmp_path)]) == 2
    assert "cannot be used" in capsys.readouterr().err


def test_only_a_host_that_can_say_is_reported_as_not_ready(tmp_path):
    assert not_ready(Location(str(tmp_path))) is None
    assert not_ready(Location("unknown:abc")) is None


class Project(type(PROJECT)):
    """Runs the report by sealing a folder, as a runner would: no notebook is executed."""

    def run_report(self, report_id, *, input_root=None, output_root=None, parameters=None):
        inputs = Path(input_root) if input_root else self.data_directory(self.reports()[0])
        folder = (Path(output_root) if output_root else self.data_root / "exports") / report_id
        commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=self.code_root, text=True).strip()
        extra = manifest(git={"commit": commit, "clean": True}, parameters=parameters or {}, lock_sha256=None,
                         inputs={"a.csv": reproduce.file_digest(inputs / "a.csv")})
        del extra["artifacts"], extra["kind"], extra["status"], extra["schema_version"]  # the folder's own
        return make_folder(folder, {"report.md": (inputs / "a.csv").read_bytes()}, manifest_extra=extra)


def test_a_run_is_built_published_and_reproduced_from_the_published_data(tmp_path, monkeypatch, capsys):
    """Through the real publications and data commands, in a throwaway checkout and local folders."""
    root = tmp_path / "code"
    (root / "config").mkdir(parents=True)
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "a.csv").write_text("x\n1\n")
    (root / ".gitignore").write_text("exports/\n")
    (root / "config" / "reports.toml").write_text(
        CONFIG + f'[locations.official]\nurl = "{tmp_path / "out"}"\nreport = "demo"\ndata = "inputs"\n'
        f'[locations.inputs]\nurl = "{tmp_path / "published-data"}"\n')
    for args in (("init", "-q"), ("add", "-A"), ("commit", "-qm", "start")):
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.com", *args], cwd=root, check=True,
                       capture_output=True)
    monkeypatch.setattr(publish_cli, "require_locked_environment", lambda root: None)
    monkeypatch.setattr(reproduce, "require_locked_environment", lambda root: None)
    commands = Reproduction(Project())  # a project of its own: it has no repository, so a push asks GitHub nothing
    commands.project.repository = ""
    at = ["--project-root", str(root)]

    assert commands.main(["build-and-publish", *at, "--to", "official", "--yes"]) == 0
    out = capsys.readouterr().out
    assert "running: data push" in out and "running: reproduce-published" in out and "identical" in out
    assert json.loads((tmp_path / "out" / "publication.json").read_text())["data"]

    assert commands.main(["reproduce-published", *at, "--from", "official"]) == 0
    out = capsys.readouterr().out
    assert "Downloading the input data the publication names" in out and out.rstrip().endswith("identical")

    pulled = str(tmp_path / "pulled")
    assert commands.publications.main([*at, "--report", "demo", "pull", "--from", "official", "--to", pulled]) == 0
    assert commands.main(["compare-exports", *at, pulled]) == 0
    assert commands.main(["reproduce", *at, pulled]) == 0  # as the hosted script's `poe reproduce <folder>` does

    assert commands.main(["build-and-publish", *at, "--to", "official", "--no-check-reproduce"]) == 0
    assert "Nothing changed since it was published, so nothing is pushed." in capsys.readouterr().out


def test_the_base_project_says_what_it_cannot_do():
    with pytest.raises(NotImplementedError, match="run_report"):
        PublishingProject().run_report("demo")


class Replacing(Project):
    """A runner that keeps `run_report`'s promise: `files` replace the report's exports only if the run succeeds."""

    files: dict[str, str] = {}
    fail = False

    def run_report(self, report_id, **_):
        destination = self.data_root / "exports" / report_id
        previous = read_manifest(destination)
        if self.fail:
            write_manifest(destination, {**previous, "status": FAILED, "failure": {"message": "the notebook failed"}})
            raise RuntimeError("the notebook failed")
        scratch = self.data_root.parent / "scratch"
        shutil.rmtree(scratch, ignore_errors=True)
        extra = manifest(git={"commit": "abc123", "clean": True}, parameters={}, lock_sha256=None, inputs={})
        del extra["artifacts"], extra["kind"], extra["status"], extra["schema_version"]  # the folder's own
        make_folder(scratch, {name: text.encode() for name, text in self.files.items()}, manifest_extra=extra)
        sealed = read_manifest(scratch)
        (scratch / MANIFEST_FILE).unlink()
        publish_files(scratch, destination, previous)
        if unlisted := compare_folder(destination, sealed).unlisted:
            sealed.update(status=MIXED, mixed_reason=f"files this run did not produce: {', '.join(unlisted)}")
        write_manifest(destination, sealed)
        return destination


@pytest.fixture
def replacing(tmp_path, monkeypatch):
    """A report built once into its exports, to publish to the folder `out`."""
    root = tmp_path / "code"
    (root / "config").mkdir(parents=True)
    (root / "config" / "reports.toml").write_text(
        CONFIG + f'[locations.official]\nurl = "{tmp_path / "out"}"\nreport = "demo"\n')
    monkeypatch.setattr(publish_cli, "require_locked_environment", lambda root: None)
    monkeypatch.setattr(publish_cli, "git_state", lambda root: {"commit": "abc123", "clean": True, "changed_files": []})
    project = Replacing()
    project.repository = ""
    commands = Reproduction(project)
    options = ["--project-root", str(root), "--to", "official", "--no-check-reproduce", "--yes"]

    def build(*extra, **files):
        Replacing.files = {f"{name}.md": text for name, text in files.items()}
        return commands.main(["build-and-publish", *options, *extra])

    yield build, root / "exports" / "demo", tmp_path / "out", monkeypatch


def published(out):
    return sorted(entry["path"] for entry in json.loads((out / "publication.json").read_text())["files"])


def test_a_build_removes_what_only_the_earlier_run_made(replacing):
    build, exports, out, _ = replacing
    assert build(report="1", old="1") == 0
    assert build(report="2") == 0
    assert not (exports / "old.md").exists() and published(out) == ["manifest.json", "report.md"]


@pytest.mark.parametrize("options", [[], ["--allow-extra-files"]])
def test_a_file_no_run_made_is_kept_and_nothing_is_published_until_it_is_moved(replacing, capsys, options):
    build, exports, out, _ = replacing
    assert build(report="1") == 0
    (exports / "notes.txt").write_text("mine")
    before = (out / "publication.json").read_bytes()
    assert build(*options, report="2") == 2
    error = capsys.readouterr().err
    assert "notes.txt" in error and "move any files no run made out of the folder" in error
    assert "stopped at check-exports" in error
    assert (exports / "notes.txt").read_text() == "mine" and (out / "publication.json").read_bytes() == before
    (exports / "notes.txt").unlink()
    assert build(report="2") == 0 and (out / "report.md").read_text() == "2"


def test_a_failed_build_cannot_be_published(replacing, capsys):
    build, exports, out, monkeypatch = replacing
    assert build(report="1") == 0
    before = (out / "publication.json").read_bytes()
    monkeypatch.setattr(Replacing, "fail", True)
    assert build(report="2") == 2
    assert "stopped at execute" in capsys.readouterr().err
    assert (exports / "report.md").read_text() == "1"  # the earlier files are still there
    assert build("--skip-build") == 2  # and cannot be published as this checkout's run
    assert "status is 'failed'" in capsys.readouterr().err
    assert (out / "publication.json").read_bytes() == before
