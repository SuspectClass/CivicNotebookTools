"""Where a snapshot may be saved when the project sits inside the folder that holds its inputs.

The project's own folders are allowed then; the rest of the input root, and a project that *is* its input
root, stay protected.
"""
import pytest

from civic_notebook_tools.snapshot.adapter import RegistrySnapshotAdapter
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


def test_the_local_config_overrides_the_snapshot_table(tmp_path):
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "reports.toml").write_text("[snapshot]\ndirectory = 'tracked'\n[reports.one]\ntitle = 'One'\nsource = 'n.py'\ninput_root = 'in'\noutput_root = 'out'\n")
    (tmp_path / "config" / "reports.local.toml").write_text("[snapshot]\ndirectory = 'mine'\n")
    assert RegistrySnapshotAdapter(tmp_path, read_defaults=False).baseline_root == tmp_path.resolve() / "mine"
    (tmp_path / "config" / "reports.local.toml").write_text("[snapshot]\npng = 'bytes'\n")
    with pytest.raises(ValueError, match="cannot set png"):
        RegistrySnapshotAdapter(tmp_path, read_defaults=False)
