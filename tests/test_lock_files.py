import pytest

from civic_notebook_tools.project.ignore_patterns import matches_ignore_patterns
from civic_notebook_tools.provenance.run_manifest import unlisted_files


@pytest.mark.parametrize("name", ["~$port.docx", ".~lock.report.docx#", "tables/~$a.xlsx"])
def test_an_open_document_does_not_count_as_a_stray_file(name, tmp_path):
    (tmp_path / name).parent.mkdir(exist_ok=True)
    (tmp_path / name).write_text("lock")
    assert matches_ignore_patterns(name)
    assert unlisted_files(tmp_path, {}) == []


def test_other_stray_files_are_still_reported(tmp_path):
    (tmp_path / "notes~$.txt").write_text("mine")
    assert unlisted_files(tmp_path, {}) == ["notes~$.txt"]
