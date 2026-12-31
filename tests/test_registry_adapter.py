"""What a project can change in the adapter that binds snapshots to its report registry."""
import pytest

from civic_notebook_tools.project.registry import ReportRegistry
from snapshot_project import SnapshotAdapter

CONFIG = '''[reports.example]
source = "example.py"
title = "Example"
input_root = "../data"
slug = "Example"
'''


@pytest.fixture
def root(tmp_path):
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "reports.toml").write_text(CONFIG)
    return tmp_path


def configure(root, text):
    (root / "config" / "reports.toml").write_text(CONFIG + text)


def test_a_subclass_keeps_its_own_timeout_unless_one_is_configured(root):
    class Quick(SnapshotAdapter):
        timeout = 7

    assert Quick(root, read_defaults=False).timeout == 7
    assert SnapshotAdapter(root, read_defaults=False).timeout == 120
    configure(root, "[snapshot]\ntimeout = 9\n")
    assert Quick(root, read_defaults=False).timeout == 9


def test_the_executed_notebook_is_matched_by_the_name_the_adapter_gives_it(root, tmp_path):
    class Named(SnapshotAdapter):
        def notebook_name_for(self, report):
            return "named.ipynb"

    exports = tmp_path / "mirror" / "exports"
    exports.mkdir(parents=True)
    adapter = Named(root, read_defaults=False)
    with pytest.raises(RuntimeError, match="example: the notebook did not write the report"):
        adapter.export_report(tmp_path / "named.ipynb", tmp_path / "mirror")
    for name in ("Example.md", "Example.docx"):
        (exports / name).write_text("x")
    adapter.export_report(tmp_path / "named.ipynb", tmp_path / "mirror")


def test_a_project_can_make_the_registry_itself(root):
    made = []

    class Made(SnapshotAdapter):
        def make_registry(self):
            made.append(super().make_registry())
            return made[-1]

    Made(root, read_defaults=False)
    assert isinstance(made[0], ReportRegistry)


def test_a_config_with_no_reports_says_so(root):
    (root / "config" / "reports.toml").write_text("[snapshot]\n")
    with pytest.raises(ValueError, match="Configure at least one report"):
        SnapshotAdapter(root)
