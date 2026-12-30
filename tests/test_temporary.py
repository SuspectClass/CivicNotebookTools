import tempfile

import pytest

from civic_notebook_tools.snapshot.temporary import unusable_tmpdir

from snapshot_commands import main


@pytest.fixture
def tmpdir_is(monkeypatch):
    def set_to(value):
        monkeypatch.setenv("TMPDIR", str(value))
        monkeypatch.setattr(tempfile, "tempdir", None)  # it is worked out once per process
    return set_to


def test_a_usable_or_unset_tmpdir_is_fine(tmp_path, tmpdir_is, monkeypatch):
    tmpdir_is(tmp_path)
    assert unusable_tmpdir() is None
    monkeypatch.delenv("TMPDIR")
    assert unusable_tmpdir() is None


def test_the_snapshot_command_refuses_a_tmpdir_that_would_be_passed_over(tmp_path, tmpdir_is, capsys):
    tmpdir_is(tmp_path / "unmounted")
    assert main(["--project-root", str(tmp_path), "verify"]) == 2
    assert "cannot be used" in capsys.readouterr().err
