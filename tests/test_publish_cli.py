"""`build-and-publish` and `reproduce-published`, with the steps they run faked."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from civic_notebook_tools import gdrive  # noqa: F401  (registers Drive locations)
from civic_notebook_tools.gdrive import gdrive_google
from civic_notebook_tools.reproduction import publish_cli
from civic_notebook_tools.storage.data_cli import DataCommands
from reproduction_project import PROJECT, Reproduction
from test_storage_publication import make_folder

COMMIT = "a" * 40


commands: list = []  # the command group of the current test's project


@pytest.fixture
def project(tmp_path, monkeypatch):
    root = tmp_path / "project"
    (root / "config").mkdir(parents=True)
    (root / "config" / "reports.toml").write_text(
        ''.join(f'[reports.{name}]\nsource = "a.py"\nslug = "{name}"\ntitle = "{name}"\ninput_root = "../data"\n'
                'required_templates = []\n' for name in ("one", "two")) +
        '[locations.first]\nurl = "published/first"\nmode = "update"\nreport = "one"\n'
        '[locations.drive]\nurl = "gdrive:abc"\nmode = "update"\nreport = "two"\n')
    state = {"clean": True, "commit": COMMIT, "changed_files": []}
    monkeypatch.setattr(publish_cli, "git_state", lambda root: state)
    monkeypatch.setattr(publish_cli, "require_locked_environment", lambda root: None)
    calls, codes = [], {}

    class Publications:
        def main(self, argv):
            calls.append(("publications", argv))
            if "pull" in argv:
                pulled = Path(argv[argv.index("--to") + 1])
                pulled.mkdir(parents=True, exist_ok=True)
                (pulled / "manifest.json").write_text(json.dumps({"git": {"commit": COMMIT}}))
            return codes.get("publications", 0)

    class Data:
        def main(self, argv):
            calls.append(("data", argv))
            return codes.get("data", 0)

    class Project(type(PROJECT)):
        def run_report(self, report_id, **kwargs):
            assert set(kwargs) <= {"output_root"}  # as `poe execute`: the report's own settings
            calls.append(("cli", ["execute", "--report", report_id,
                                  *(["--output-root", str(kwargs["output_root"])] if kwargs else [])]))
            if codes.get("cli"):
                raise ValueError("no")
            if report_id in codes.get("broken", ()):
                raise RuntimeError("the notebook failed")
            return self.output_folder(next(r for r in self.reports() if r.id == report_id), kwargs.get("output_root"))

    commands[:] = [Reproduction(Project(), publications=Publications(), data=Data())]

    def fake_reproduce(baseline, **options):
        calls.append(("reproduce", options))
        return codes.get("reproduce", 0)

    monkeypatch.setattr(publish_cli.reproduce, "reproduce", fake_reproduce)
    monkeypatch.setattr(publish_cli.Publisher, "check_exports", lambda self, report, allow_extra: 0)
    monkeypatch.setattr(publish_cli.Publisher, "pull_published", lambda self, location, report, destination: False)
    return root, calls, codes, state


def run(root, command, *args):
    return commands[0].main([command, "--project-root", str(root), *args])


def names(calls):
    return [name for name, _ in calls]


def test_the_locations_report_is_built_and_pushed(project):
    root, calls, _, _ = project
    assert run(root, "build-and-publish", "--to", "first", "--no-check-reproduce") == 0
    assert names(calls) == ["cli", "publications", "publications"]
    assert "execute" in calls[0][1]
    assert all(argv[argv.index("--report") + 1] == "one" for _, argv in calls)
    assert calls[1][1][-4:] == ["push", "--to", "first", "--strict"] and calls[2][1][-3:] == ["verify", "--at", "first"]


def test_skip_build_only_pushes_and_a_dry_run_runs_nothing(project, capsys):
    root, calls, _, state = project
    assert run(root, "build-and-publish", "--to", "first", "--dry-run") == 0
    assert calls == [] and "would run: reproduce-published (report one, location first)" in capsys.readouterr().out
    state["clean"] = False
    assert run(root, "build-and-publish", "--to", "first", "--skip-build", "--no-check-reproduce") == 0
    assert names(calls) == ["publications", "publications"]


@pytest.mark.parametrize("args, text", [
    ((), "Which location?"),
    (("--to", "nowhere"), "Unknown location"),
    (("--to", "./folder"), "Which report?"),
    (("--to", "first", "--report", "two"), "holds the report 'one'"),
    (("--to", "drive"), "Google Drive needs"),
])
def test_problems_are_found_before_anything_is_built(project, monkeypatch, capsys, args, text):
    root, calls, _, _ = project
    monkeypatch.setattr(gdrive_google, "TOKEN_FILE", root / "no-token.json")
    assert run(root, "build-and-publish", *args) == 2
    assert calls == [] and text in capsys.readouterr().err


def test_a_location_updated_in_place_without_a_report_stops_before_the_build(project, capsys):
    root, calls, _, _ = project
    config = root / "config" / "reports.toml"
    config.write_text(config.read_text().replace('report = "one"\n', ""))
    assert run(root, "build-and-publish", "--to", "first", "--report", "one") == 2
    assert calls == [] and 'add report = "one" to [locations.first]' in capsys.readouterr().err


def test_an_unclean_tree_stops_before_anything_is_built(project, capsys):
    root, calls, _, state = project
    state.update(clean=False, changed_files=["a.py"])
    assert run(root, "build-and-publish", "--to", "first") == 2
    assert calls == [] and "not clean" in capsys.readouterr().err


def test_a_failing_step_stops_the_rest(project, capsys):
    root, calls, codes, _ = project
    codes["cli"] = 2
    assert run(root, "build-and-publish", "--to", "first") == 2
    assert names(calls) == ["cli"] and "stopped at execute" in capsys.readouterr().err


def test_an_identical_publication_leaves_nothing_behind_and_keep_or_dir_are_passed_on(project, tmp_path):
    root, calls, _, _ = project
    assert run(root, "reproduce-published", "--from", "first", "--dir", str(tmp_path / "pulled")) == 0
    assert not (tmp_path / "pulled").exists()
    options = calls[-1][1]
    assert options["local_fallback"] is False and options["force"] is False
    assert options["data_to"] == (tmp_path / "pulled-data").resolve()
    assert run(root, "reproduce-published", "--from", "first", "--dir", str(tmp_path / "kept"), "--keep") == 0
    assert (tmp_path / "kept" / "manifest.json").is_file() and calls[-1][1]["keep"] is True


def test_another_commit_is_rerun_with_a_note_and_a_difference_is_kept(project, tmp_path, capsys):
    root, calls, codes, state = project
    state["commit"] = "b" * 40
    codes["reproduce"] = 1
    assert run(root, "reproduce-published", "--from", "first", "--dir", str(tmp_path / "pulled")) == 1
    assert calls[-1][1]["force"] is True and (tmp_path / "pulled").is_dir()
    assert "This checkout was not moved" in capsys.readouterr().err


def test_the_input_data_is_published_before_the_report(project, monkeypatch):
    root, calls, codes, _ = project
    config = root / "config" / "reports.toml"
    config.write_text(config.read_text().replace('report = "one"\n', 'report = "one"\ndata = "inputs"\n')
                      + '[locations.inputs]\nurl = "published/inputs"\nmode = "update"\n')
    assert run(root, "build-and-publish", "--to", "first", "--yes", "--no-check-reproduce") == 0
    assert names(calls) == ["cli", "data", "publications", "publications"]
    assert calls[1][1][-4:] == ["push", "--to", "inputs", "--yes"]
    calls.clear()
    codes["data"] = 1  # data that is not published stops the report push
    assert run(root, "build-and-publish", "--to", "first", "--no-check-reproduce") == 1
    assert names(calls) == ["cli", "data"] and "--yes" not in calls[1][1]


@pytest.fixture
def published(project, monkeypatch):
    """Something is published; comparing finds the files in `differences`, and the question is answered by `answer`."""
    root, calls, _, _ = project
    found = SimpleNamespace(differences=[], changed=[], answer=True)

    def compare(published, candidate, *, project_root, adapter_class, review):
        calls.append(("compare", []))
        rows = [SimpleNamespace(name=name, same=False) for name in found.changed]
        return SimpleNamespace(differences=found.differences, provenance=rows)

    monkeypatch.setattr(publish_cli.Publisher, "pull_published", lambda self, location, report, destination: True)
    monkeypatch.setattr(publish_cli, "as_published", lambda folder, destination: destination)
    monkeypatch.setattr(publish_cli, "compare_exports", compare)
    monkeypatch.setattr(publish_cli, "comparison_text", lambda *args, **kwargs: "compared")
    monkeypatch.setattr(publish_cli.data_cli, "confirmed", lambda question: found.answer)
    return root, calls, found


def test_a_declined_difference_publishes_nothing(published):
    root, calls, found = published
    found.differences.append("report.docx")
    found.answer = False
    assert run(root, "build-and-publish", "--to", "first", "--no-check-reproduce") == 1
    assert names(calls) == ["cli", "compare"]
    calls.clear()
    assert run(root, "build-and-publish", "--to", "first", "--no-check-reproduce", "--yes") == 0
    assert names(calls) == ["cli", "compare", "publications", "publications"]


def test_only_the_files_that_would_be_sent_are_compared(tmp_path):
    exports = make_folder(tmp_path / "exports", {"figures/map.png": b"map"})
    (exports / ".DS_Store").write_text("Finder")
    (exports / "notes.txt").write_text("added after the run")
    copied = publish_cli.as_published(exports, tmp_path / "to-publish")
    assert sorted(path.relative_to(copied).as_posix() for path in copied.rglob("*") if path.is_file()) == [
        "figures/map.png", "manifest.json"]


def test_an_unpublished_folder_is_told_apart_from_a_failure(tmp_path):
    with pytest.raises(publish_cli.NothingPublished):
        publish_cli.open_for_pull(publish_cli.Location(str(tmp_path), "update"), tmp_path, "one")


def test_nothing_changed_pushes_nothing_but_still_reruns_and_yes_publishes_anyway(published):
    root, calls, _ = published
    assert run(root, "build-and-publish", "--to", "first") == 0
    assert names(calls) == ["cli", "compare", "publications", "publications", "reproduce"]
    assert [argv[-3] for name, argv in calls if name == "publications"][0] == "verify"  # verify and pull, no push
    calls.clear()
    assert run(root, "build-and-publish", "--to", "first", "--yes", "--no-check-reproduce") == 0
    assert any("push" in argv for name, argv in calls if name == "publications")


@pytest.mark.parametrize("answer, pushed", [(True, True), (False, False)])
def test_identical_files_made_from_something_else_are_asked_about(published, answer, pushed):
    root, calls, found = published
    found.changed.append("code commit")
    found.answer = answer
    assert run(root, "build-and-publish", "--to", "first", "--no-check-reproduce") == 0
    assert any("push" in argv for name, argv in calls if name == "publications") is pushed


def test_each_check_can_be_turned_off(published):
    root, calls, _ = published
    assert run(root, "build-and-publish", "--to", "first", "--no-compare-published", "--no-check-reproduce",
               "--allow-extra-files") == 0
    assert names(calls) == ["cli", "publications", "publications"] and "--strict" not in calls[1][1]


@pytest.mark.parametrize("held, options, answer, code, pushed", [
    (True, [], False, 0, True),
    (False, [], True, 0, True),
    (False, [], False, 1, False),
    (False, ["--yes"], False, 0, True),
])
def test_without_a_data_push_the_published_data_is_checked(published, monkeypatch, held, options, answer, code, pushed):
    root, calls, found = published
    found.answer = answer
    config = root / "config" / "reports.toml"
    config.write_text(config.read_text().replace('report = "one"\n', 'report = "one"\ndata = "inputs"\n')
                      + '[locations.inputs]\nurl = "published/inputs"\nmode = "update"\n')

    def matching(storage, inputs):
        if not held:
            raise publish_cli.PublishError("No version of the published data matches")

    monkeypatch.setattr(publish_cli, "sealed_manifest", lambda folder: {"inputs": {}})
    monkeypatch.setattr(publish_cli, "open_for_pull", lambda *args, **kwargs: (None, ""))
    monkeypatch.setattr(publish_cli, "version_matching", matching)
    assert run(root, "build-and-publish", "--to", "first", "--no-push-data", "--no-compare-published",
               "--no-check-reproduce", *options) == code
    assert any("push" in argv for name, argv in calls if name == "publications") is pushed


@pytest.fixture
def several(project, monkeypatch):
    """Reports `one` and `two` have guide locations; report `draft` has none."""
    root, calls, codes, _ = project
    config = root / "config" / "reports.toml"
    text = config.read_text()
    for name, where in (("one", "first"), ("two", "second")):
        text = text.replace(f"[reports.{name}]\n", f'[reports.{name}]\nguide_location = "{where}"\n')
    config.write_text(text + '[reports.draft]\nsource = "a.py"\nslug = "draft"\ntitle = "d"\ninput_root = "../data"\n'
                      'required_templates = []\n[locations.second]\nurl = "published/second"\nmode = "update"\nreport = "two"\n')
    return root, calls, codes


def built(calls):
    return [argv[argv.index("--report") + 1] for name, argv in calls if name == "cli" and "execute" in argv]


def test_all_does_each_report_that_has_a_guide_location_one_at_a_time(several, capsys):
    root, calls, _ = several
    assert run(root, "build-and-publish", "--all", "--no-check-reproduce") == 0
    assert built(calls) == ["one", "two"] and "skipping draft" in capsys.readouterr().out
    calls.clear()
    assert run(root, "build-and-publish", "--all", "--skip-report", "one", "--no-check-reproduce") == 0
    assert built(calls) == ["two"]
    calls.clear()
    assert run(root, "build-and-publish", "--report", "two", "--report", "one", "--no-check-reproduce") == 0
    assert built(calls) == ["two", "one"]


@pytest.mark.parametrize("options, command", [
    (["--all", "--yes"], "--all --skip-report one --no-check-reproduce --yes"),
    (["--report", "one", "--report", "two"], "--report two --no-check-reproduce"),
])
def test_a_failure_says_how_to_continue(several, capsys, options, command):
    root, calls, codes = several
    codes["broken"] = ["two"]
    assert run(root, "build-and-publish", *options, "--no-check-reproduce") == 2
    message = capsys.readouterr().err
    assert "Finished: one. Not finished: two." in message
    assert f"poetry run poe build-and-publish {command}\n" in message
    assert "RuntimeError: the notebook failed" in message


@pytest.mark.parametrize("options", [
    ["--all", "--report", "one"],
    ["--all", "--to", "elsewhere"],
    ["--skip-report", "one"],
    ["--report", "one", "--report", "draft"],
    ["--all", "--skip-report", "typo"],
])
def test_options_that_do_not_fit_are_refused_before_anything_runs(several, options):
    root, calls, _ = several
    assert run(root, "build-and-publish", *options) == 2
    assert calls == []


def test_reports_sharing_a_data_location_are_warned_about(several, capsys):
    root, _, _ = several
    config = root / "config" / "reports.toml"
    text = config.read_text()
    for where in ("first", "second"):
        text = text.replace(f"[locations.{where}]\n", f'[locations.{where}]\ndata = "inputs"\n')
    config.write_text(text + '[locations.inputs]\nurl = "published/inputs"\nmode = "update"\n')
    publish_cli.Publisher(PROJECT.at(root)).warn_shared_data(["one"])
    assert "one and two publish their input data to the same location, inputs" in capsys.readouterr().err


def test_a_build_deletes_nothing_first_and_prints_what_execute_printed(project, capsys):
    root, _, _, _ = project
    assert run(root, "build-and-publish", "--to", "first", "--no-check-reproduce") == 0
    out = capsys.readouterr().out
    assert "running: execute\n\nRun successful\n" in out and "clean" not in out
    assert f"Exports:  {root.resolve() / 'exports' / 'one'}\n" in out


def test_a_project_without_a_run_report_is_told_so(project, capsys):
    root, _, _, _ = project
    publisher = publish_cli.Publisher(PROJECT.at(root))
    assert publisher.execute("one") == 2
    assert "does not say how to run a report (run_report)" in capsys.readouterr().err


def test_a_project_can_replace_a_step(project):
    root, calls, _, _ = project

    class Publisher(publish_cli.Publisher):
        def execute(self, report):
            calls.append(("own", [report]))
            return 0

    commands[0].publisher_class = Publisher
    assert run(root, "build-and-publish", "--to", "first", "--no-check-reproduce") == 0
    assert ("own", ["one"]) in calls


def test_the_default_publications_and_data_groups_are_the_librarys():
    assert isinstance(Reproduction(PROJECT).data, DataCommands)


@pytest.mark.parametrize("url", ["gdrive:abc123", "https://drive.google.com/drive/folders/abc123"])
def test_a_missing_drive_sign_in_stops_before_anything_is_built(url, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr("civic_notebook_tools.gdrive.gdrive.not_ready", lambda: "sign in first")
    publisher = publish_cli.Publisher.__new__(publish_cli.Publisher)
    assert publisher.preflight(None, "demo", "there", SimpleNamespace(url=url)) != 0
    assert "sign in first" in capsys.readouterr().err


def test_an_output_root_is_built_into_and_published_from(project):
    root, calls = project[0], project[1]
    assert run(root, "build-and-publish", "--to", "first", "--output-root", "out", "--yes") == 0
    built = str(root.resolve() / "out" / "one")
    assert ("cli", ["execute", "--report", "one", "--output-root", "out"]) in calls
    [push] = [argv for name, argv in calls if name == "publications" and "push" in argv]
    assert push[push.index("--from") + 1] == built
