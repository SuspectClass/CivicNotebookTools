"""Where a snapshot may be saved when the project sits inside the folder that holds its inputs.

The project's own folders are allowed then; the rest of the input root, and a project that *is* its input
root, stay protected.
"""
import pytest

from civic_notebook_tools.snapshot.base import snapshot_directory
import snapshot_commands as snapshot_cli
from snapshot_project import SnapshotAdapter


@pytest.fixture
def captured(monkeypatch):
    seen = []
    monkeypatch.setattr(SnapshotAdapter, "capture", lambda self, destination, kernel: seen.append(destination))
    monkeypatch.setattr(SnapshotAdapter, "_set_link", lambda self, name, destination: None)
    return seen


def _project(tmp_path, input_root):
    top = tmp_path / "top"
    code = top / "code"
    (code / "config").mkdir(parents=True)
    (code / "notebooks").mkdir()
    (code / "notebooks" / "r.py").write_text('# %% tags=["parameters"]\nX = 1\n')
    (code / "config" / "reports.toml").write_text(
        '[reports.r]\nsource = "notebooks/r.py"\nslug = "r"\ntitle = "R"\n'
        f'input_root = "{input_root}"\nrequired_templates = []\n'
    )
    return top, code


def _try(code, destination):
    return snapshot_cli.main(["--project-root", str(code), "capture", "--no-cleanup", str(destination)])


def test_a_destination_inside_the_project_is_allowed_when_the_input_root_is_its_parent(tmp_path, captured):
    top, code = _project(tmp_path, "..")
    assert _try(code, code / ".snapshots" / "one") == 0
    assert captured == [code / ".snapshots" / "one"]


def test_a_destination_elsewhere_in_the_input_root_is_still_refused(tmp_path, captured, capsys):
    top, code = _project(tmp_path, "..")
    assert _try(code, top / "data" / "snapshot") == 2
    assert "outside every input root" in capsys.readouterr().err
    assert captured == []


def test_a_project_that_is_its_own_input_root_stays_protected(tmp_path, captured, capsys):
    top, code = _project(tmp_path, ".")
    assert _try(code, code / ".snapshots" / "one") == 2
    assert "outside every input root" in capsys.readouterr().err
    assert captured == []


@pytest.mark.parametrize(("named", "expected"), [
    ("{tmp}/elsewhere", "{tmp}/elsewhere"),
    ("~/captures", "{home}/captures"),
    ("../beside", "../beside"),
    ("", "configured"),
])
def test_the_environment_can_say_where_captures_are(tmp_path, monkeypatch, named, expected):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("SNAPSHOT_DIR", named.format(tmp=tmp_path))
    assert snapshot_directory({"directory": "configured"}) == expected.format(tmp=tmp_path, home=tmp_path / "home")
