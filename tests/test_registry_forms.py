"""The two forms of the report registry."""
import pytest

from civic_notebook_tools.project.registry import ReportRegistry

BODY = 'source = "x.py"\ntitle = "T"\ninput_root = "data"\n'


def _write(tmp_path, text):
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "reports.toml").write_text(text)
    return tmp_path


def test_a_report_is_a_table_named_by_its_id(tmp_path):
    root = _write(tmp_path, f"[reports.a]\n{BODY}\n[reports.b]\n{BODY}")
    assert [report.id for report in ReportRegistry(root).reports()] == ["a", "b"]
    assert ReportRegistry(root).report("b").id == "b"


def test_the_list_form_a_capture_or_past_run_saved_is_still_read(tmp_path):
    root = _write(tmp_path, f'[[reports]]\nid = "a"\n{BODY}')
    assert ReportRegistry(root).report("a").id == "a"


def test_duplicate_ids_are_rejected_in_the_list_form(tmp_path):
    entry = f'[[reports]]\nid = "a"\n{BODY}'
    with pytest.raises(ValueError, match="Duplicate"):
        ReportRegistry(_write(tmp_path, entry + entry)).reports()


def test_a_table_that_names_another_id_is_rejected(tmp_path):
    root = _write(tmp_path, f'[reports.a]\nid = "b"\n{BODY}')
    with pytest.raises(ValueError, match="Report 'a' has a different id: 'b'"):
        ReportRegistry(root).reports()
