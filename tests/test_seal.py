"""Sealing a run's exports."""
from dataclasses import dataclass

import pytest

from civic_notebook_tools.provenance.input_files import InputFiles
from civic_notebook_tools.provenance.run_manifest import COMPLETE, read_manifest
from civic_notebook_tools.provenance.seal import Run, Sealer, compare_folder


@dataclass(frozen=True)
class Report:
    id: str = "example"


@pytest.fixture
def run(tmp_path):
    (tmp_path / "data").mkdir()
    (tmp_path / "data" / "a.csv").write_text("x")
    exports = tmp_path / "exports"
    InputFiles(tmp_path / "data", exports).file("a.csv")
    (exports / "report.md").write_text("hello")
    return Run(tmp_path, tmp_path / "data", Report(), "config/reports.toml", {"YEAR": 1},
               {"commit": None, "clean": None, "changed_files": []}, None), exports


def test_a_sealed_folder_lists_its_files_and_inputs(run):
    info, exports = run
    manifest = Sealer().seal(info, exports)
    assert manifest == read_manifest(exports)
    assert (manifest["status"], manifest["report_id"]) == (COMPLETE, "example")
    assert list(manifest["inputs"]) == ["a.csv"] and list(manifest["artifacts"]) == ["report.md"]
    assert compare_folder(exports, manifest).problems() == []


def test_the_seal_says_which_operating_system_files_it_left_out(run, capsys):
    info, exports = run
    (exports / "._report.md").write_bytes(b"\x00")
    assert "._report.md" not in Sealer().seal(info, exports)["artifacts"]
    assert "so not listed: ._report.md" in capsys.readouterr().out


def test_a_subclass_adds_fields_but_cannot_replace_standard_ones(run):
    info, exports = run

    class Sources(Sealer):
        def extra_fields(self, run, inputs):
            return {"input_sources": sorted(inputs)}

    assert Sources().seal(info, exports)["input_sources"] == ["a.csv"]

    class Bad(Sealer):
        def extra_fields(self, run, inputs):
            return {"status": "complete"}

    InputFiles(info.input_root, exports / "other").file("a.csv")
    with pytest.raises(ValueError, match="may not replace"):
        Bad().seal(info, exports / "other")


def test_a_run_that_recorded_no_inputs_is_refused(run, tmp_path):
    info, _ = run
    (tmp_path / "empty").mkdir()
    with pytest.raises(RuntimeError, match="recorded no input files"):
        Sealer().seal(info, tmp_path / "empty")
