"""The report fields the exporter reads, and the checks the registry makes on them."""
import pytest

from civic_notebook_tools.export.report import DocumentReport, DocumentReportRegistry


def registry(tmp_path, *entries):
    (tmp_path / "config").mkdir(exist_ok=True)
    (tmp_path / "config" / "reports.toml").write_text("".join(
        f'[reports.{name}]\nsource = "r.py"\ntitle = "T"\ninput_root = "data"\n{fields}\n' for name, fields in entries))
    return DocumentReportRegistry(tmp_path)


def test_a_report_names_its_files_from_the_slug(tmp_path):
    plain, guided = registry(tmp_path, ("a", 'slug = "one"\nrequired_templates = []'),
                             ("b", 'slug = "two"\nrequired_templates = []\nguide_sections = ["intro"]')).reports()
    assert isinstance(plain, DocumentReport) and plain.report_files == ["one.md", "one.docx"]
    assert guided.report_files == ["two.md", "two.docx", "two-data-and-methods.md", "two-data-and-methods.docx"]


@pytest.mark.parametrize("entries,message", [
    ([("a", 'slug = "../x"\nrequired_templates = []')], "Unsafe"),
    ([("a", 'slug = "x"\nrequired_templates = ["s", "s"]')], "Duplicate required identifier"),
    ([("a", 'slug = "x"\nrequired_templates = []'), ("b", 'slug = "x"\nrequired_templates = []')], "Duplicate report output slug"),
])
def test_the_registry_refuses(tmp_path, entries, message):
    with pytest.raises(ValueError, match=message):
        registry(tmp_path, *entries).reports()


def test_a_project_may_allow_other_slugs(tmp_path):
    class Upper(DocumentReportRegistry):
        def check_slug(self, slug):
            pass

    reports = registry(tmp_path, ("a", 'slug = "UP PER"\nrequired_templates = []'))
    assert Upper(reports.root).reports()[0].slug == "UP PER"
