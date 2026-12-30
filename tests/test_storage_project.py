"""What a project and another storage host plug into the storage module, and the commands they end up with."""
import json
from pathlib import Path

import pytest

from civic_notebook_tools.commands.command_line import CommandLine
from civic_notebook_tools.commands.describe import describe
from civic_notebook_tools.storage import locations
from civic_notebook_tools.storage.cli import PublicationCommands
from civic_notebook_tools.storage.data_cli import DataCommands
from civic_notebook_tools.storage.local import LocalStorage
from storage_project import CONFIG, PROJECT, Project, publications
from test_storage_publication import make_folder

EXPECTED = Path(__file__).parent / "expected_output" / "storage_commands.txt"

LOCATIONS = """
[locations.official]
url = "../published/official"
mode = "update"
report = "demo"
"""


@pytest.fixture
def project(tmp_path):
    code = tmp_path / "code"
    (code / "config").mkdir(parents=True)
    (code / "config" / "reports.toml").write_text(CONFIG + LOCATIONS)
    make_folder(code / "exports" / "demo")
    return code


def command_line():
    return CommandLine([PublicationCommands(PROJECT), DataCommands(PROJECT)], prog="tool")


def test_the_storage_commands_and_options_are_the_expected_ones():
    assert describe(command_line().parser(), "tool") == EXPECTED.read_text()


def test_each_group_runs_from_a_command_line_and_on_its_own(project, capsys):
    assert command_line().main(["publications", "--project-root", str(project), "--report", "demo", "push"]) == 0
    assert command_line().run_group("publications", ["--project-root", str(project), "--report", "demo", "verify"]) == 0
    with pytest.raises(SystemExit):
        command_line().run_group("data", ["--help"])
    assert capsys.readouterr().out.count("usage: data [-h]") == 1


def test_a_project_says_where_its_runs_and_data_are(project, tmp_path, capsys):
    class Elsewhere(Project):
        def output_folder(self, report):
            return self.data_root / "made" / "here"

    make_folder(project / "made" / "here")
    assert PublicationCommands(Elsewhere()).main(["--project-root", str(project), "--report", "demo", "push"]) == 0
    assert "/made/here" in capsys.readouterr().out


def test_binding_a_project_to_a_root_leaves_the_original_unbound(project):
    bound = PROJECT.at(project)
    assert bound.code_root == bound.data_root == project.resolve() and not hasattr(PROJECT, "code_root")
    report, = bound.reports()
    assert bound.data_directory(report) == project.resolve().parent / "data"
    assert bound.output_folder(report) == project.resolve() / "exports" / "demo"


def test_a_publication_names_the_projects_generator(project, tmp_path):
    class Named(Project):
        generator = "example/1"

    assert PublicationCommands(Named()).main(["--project-root", str(project), "--report", "demo", "push"]) == 0
    record = json.loads((tmp_path / "published" / "official" / "publication.json").read_text())
    assert record["generator"] == "example/1"


def test_without_a_repository_a_push_prints_no_line_and_a_guide_section_is_refused(project, monkeypatch, capsys):
    monkeypatch.setattr("civic_notebook_tools.storage.cli.head_commit", lambda code_dir: "c0ffee1")

    class Unnamed(Project):
        repository = ""

    assert PublicationCommands(Unnamed()).main(["--project-root", str(project), "--report", "demo", "push"]) == 0
    assert "curl" not in capsys.readouterr().out
    assert Unnamed().reproduce_section("", "v1") == ""
    with pytest.raises(ValueError, match="needs the project's repository"):
        Unnamed().reproduce_section("file:///x/publication.json", "v1")
    section = Project(repository="someone/theirs").reproduce_section("file:///x/publication.json", "v1")
    assert "https://raw.githubusercontent.com/someone/theirs/v1/scripts/bootstrap.sh" in section
    assert "https://github.com/someone/theirs#prerequisites" in section


class Host(LocalStorage):
    """A host that gives a file its id only once it is there, and can lock files: what Google Drive does."""

    assigns_ids_on_create = True
    locked: set = set()

    def reference(self, file_id):
        return f"host-file:{file_id}"

    def write(self, path, data, *, pin=False):
        entry = super().write(path, data, pin=pin)
        self.locked.add(self.root / path)
        return entry

    def is_locked(self, path):
        return self.root / path in self.locked

    def set_locked(self, path, locked):
        changed = self.is_locked(path) != locked
        (self.locked.add if locked else self.locked.discard)(self.root / path)
        return changed


class Backend:
    def __init__(self, root):
        self.root = root

    def parse_url(self, url):
        return url.removeprefix("host:") if url.startswith("host:") else None

    def open_for_push(self, ref, mode, project_root, new_folder):
        return Host(self.root / ref), f"host folder {ref}"

    def open_for_pull(self, ref, mode, project_root, report_id, write=False, record="publication.json"):
        return Host(self.root / ref), f"host folder {ref}"


def test_a_registered_host_is_opened_by_its_scheme_and_can_be_reserved_and_locked(project, tmp_path, monkeypatch, capsys):
    monkeypatch.setattr(locations, "_BACKENDS", {})
    target = ["--project-root", str(project), "--report", "demo"]
    assert publications([*target, "push", "--to", "host:live"]) == 1
    assert "not available yet" in capsys.readouterr().err

    locations.register_backend(Backend(tmp_path / "host"), "host")
    assert publications([*target, "reserve", "--to", "host:live"]) == 0
    assert capsys.readouterr().out.rstrip().endswith("reserved")
    assert publications([*target, "reserve", "--to", "host:live"]) == 0
    assert capsys.readouterr().out.rstrip().endswith("already reserved")
    assert publications([*target, "push", "--to", "host:live"]) == 0
    capsys.readouterr()
    assert publications([*target, "unlock", "--at", "host:live"]) == 0
    assert "Unlocked " in capsys.readouterr().out
    assert publications([*target, "verify", "--at", "host:live"]) == 0
    assert "not locked against edits:" in capsys.readouterr().out
    assert publications([*target, "lock", "--at", "host:live"]) == 0
    assert "Locked " in capsys.readouterr().out
