"""A location says which report it holds: `publications` reads one from the other and refuses a mismatch."""
import pytest

from civic_notebook_tools.storage.base import LocationError
from civic_notebook_tools.storage.cli import locate
from civic_notebook_tools.storage.locations import Location
from test_storage_cli import project, run  # noqa: F401  (project is a fixture)
from test_storage_publication import make_folder

LOCATIONS = {
    "demo-test": Location("a", name="demo-test", report="demo"),
    "demo-release": Location("b", name="demo-release", report="demo"),
    "other-test": Location("c", name="other-test", report="other"),
    "snapshots": Location("d", "new", name="snapshots"),
    "undeclared": Location("e", name="undeclared"),
}


@pytest.mark.parametrize("command, report, choice, expected", [
    ("push", None, "demo-release", ("demo", "demo-release")),
    ("push", "demo", "demo-test", ("demo", "demo-test")),  # agreeing is fine
    ("verify", "other", None, ("other", "other-test")),  # the one location that declares it
    ("push", "demo", "../rehearsal", ("demo", "../rehearsal")),
    ("push", "other", "snapshots", ("other", "snapshots")),  # a folder per push: nothing to declare
    ("push", None, "snapshots", (None, "snapshots")),
])
def test_the_report_and_location_fill_each_other_in(command, report, choice, expected):
    assert locate(command, report, choice, LOCATIONS) == expected


@pytest.mark.parametrize("command, report, choice, text", [
    ("push", "demo", "other-test", "holds the report 'other', not 'demo'"),
    ("push", "demo", None, "Several locations declare the report 'demo'.*choose one with --to"),
    ("pull", "third", None, "No location declares the report 'third'.*--from"),
    ("push", None, None, "Which location\\? Give --to"),
    ("push", "demo", "undeclared", r'add report = "demo" to \[locations\.undeclared\]'),
    ("verify", None, "undeclared", r'add report = "<report id>" to \[locations\.undeclared\]'),
])
def test_a_wrong_missing_or_ambiguous_location_is_refused(command, report, choice, text):
    with pytest.raises(LocationError, match=text):
        locate(command, report, choice, LOCATIONS)


def _declare(project, report):  # noqa: F811
    config = project / "config" / "reports.toml"
    config.write_text(config.read_text().replace('report = "demo"\n', f'report = "{report}"\n'))


def test_the_commands_refuse_another_reports_location(project, capsys, tmp_path):  # noqa: F811
    _declare(project, "other")
    assert run(project, "--report", "demo", "push", "--to", "official") == 1
    assert "holds the report 'other'" in capsys.readouterr().err
    assert not (tmp_path / "published").exists()


def test_a_push_over_another_reports_publication_is_refused(project, capsys, tmp_path):  # noqa: F811
    make_folder(project / "exports" / "demo", manifest_extra={"report_id": "demo"})
    assert run(project, "push", "--to", "official") == 0
    published = (tmp_path / "published" / "official" / "publication.json").read_bytes()
    config = project / "config" / "reports.toml"
    config.write_text(config.read_text().replace("demo", "renamed"))
    make_folder(project / "exports" / "renamed", manifest_extra={"report_id": "renamed"})
    capsys.readouterr()
    assert run(project, "push", "--to", "official") == 1
    assert "holds a publication of the report 'demo', not 'renamed'" in capsys.readouterr().err
    assert (tmp_path / "published" / "official" / "publication.json").read_bytes() == published
    assert run(project, "push", "--to", "official", "--replaces", "someone-else") == 1  # the old id has to be the one published there
    assert (tmp_path / "published" / "official" / "publication.json").read_bytes() == published

    assert run(project, "push", "--to", "official", "--replaces", "demo") == 0
    assert run(project, "verify", "--at", "official") == 0
    assert run(project, "push", "--to", "official") == 0  # the location now holds the new id, so no flag is needed again


@pytest.mark.parametrize("command", [
    ["push", "--to"], ["reserve", "--to"], ["list", "--at"], ["snapshots", "--at"], ["verify", "--at"],
    ["rollback", "v1", "--at"], ["lock", "--at"], ["unlock", "--at"], ["pull", "--to", "pulled", "--from"],
])
def test_every_command_refuses_an_undeclared_location_updated_in_place(project, capsys, tmp_path, command):  # noqa: F811
    config = project / "config" / "reports.toml"
    config.write_text(config.read_text().replace('report = "demo"\n', ""))
    assert run(project, "--report", "demo", *command, "official") == 1
    assert 'add report = "demo" to [locations.official]' in capsys.readouterr().err
    assert not (tmp_path / "published").exists()


def test_a_new_location_and_a_folder_need_declare_nothing(project, tmp_path):  # noqa: F811
    assert run(project, "--report", "demo", "push", "--to", "releases") == 0
    assert run(project, "--report", "demo", "push", "--to", str(tmp_path / "by-hand")) == 0
    assert (tmp_path / "by-hand" / "publication.json").is_file()
