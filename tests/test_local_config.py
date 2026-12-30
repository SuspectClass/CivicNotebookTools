import subprocess

import pytest

from civic_notebook_tools.project import local_config


def test_a_local_table_overrides_key_by_key_and_descends_into_nested_tables(tmp_path):
    config = tmp_path / "reports.toml"
    config.write_text("")
    (tmp_path / "reports.local.toml").write_text("[x]\na = 2\n[x.n]\nb = 3\n")
    tracked = {"a": 1, "keep": True, "n": {"b": 1, "c": 9}}
    assert local_config.table(config, "x", tracked) == {"a": 2, "keep": True, "n": {"b": 3, "c": 9}}


def test_without_a_local_file_or_table_the_tracked_table_is_returned(tmp_path):
    config = tmp_path / "reports.toml"
    config.write_text("")
    assert local_config.table(config, "x", {"a": 1}) == {"a": 1}
    (tmp_path / "reports.local.toml").write_text("[other]\na = 2\n")
    assert local_config.table(config, "x", {"a": 1}) == {"a": 1}


def test_a_locked_key_cannot_be_set_locally(tmp_path):
    config = tmp_path / "reports.toml"
    config.write_text("")
    (tmp_path / "reports.local.toml").write_text("[x]\na = 2\n")
    with pytest.raises(ValueError, match="cannot set a"):
        local_config.table(config, "x", {"a": 1}, locked=("a",))


def test_a_worktree_without_its_own_file_uses_the_main_checkouts(tmp_path, monkeypatch):
    monkeypatch.delenv("NOTEBOOK_PROJECT_ROOT", raising=False)
    main, worktree = tmp_path / "main", tmp_path / "worktree"
    (main / "config").mkdir(parents=True)
    (main / "config" / "reports.toml").write_text("")

    def git(*args):
        subprocess.run(["git", "-C", str(main), "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
                       check=True, capture_output=True)

    git("init", "-q")
    git("add", "-A")
    git("commit", "-qm", "start")
    git("worktree", "add", "-q", str(worktree))
    (main / "config" / "reports.local.toml").write_text("[x]\na = 2\n")
    config = worktree / "config" / "reports.toml"
    assert local_config.table(config, "x", {"a": 1}) == {"a": 2}
    (worktree / "config" / "reports.local.toml").write_text("[x]\na = 3\n")
    assert local_config.table(config, "x", {"a": 1}) == {"a": 3}
