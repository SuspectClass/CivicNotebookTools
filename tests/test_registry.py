"""The report registry, path rules, and subclassing them."""
from dataclasses import dataclass

import pytest

from civic_notebook_tools.project.paths import expand_inputs, location_path, relative_path, safe_name
from civic_notebook_tools.project.registry import Report, ReportRegistry

ENTRY = '''[[reports]]
id = "example"
source = "notebooks/example.py"
slug = "example"
title = "Example"
input_root = "../data"
required_templates = []
'''


@pytest.fixture
def root(tmp_path):
    (tmp_path / "config").mkdir()
    (tmp_path / "config" / "reports.toml").write_text(ENTRY + 'parameters = {YEAR = 2025}\n')
    (tmp_path / "notebooks").mkdir()
    (tmp_path / "notebooks" / "example.py").write_text('# %% tags=["parameters"]\nYEAR = 2024\nLIMIT = 5\n')
    return tmp_path


def test_parameters_layer_notebook_defaults_report_and_overrides(root):
    registry = ReportRegistry(root)
    report = registry.report("example")
    assert registry.effective_parameters(report) == {"YEAR": 2025, "LIMIT": 5}
    assert registry.effective_parameters(report, {"LIMIT": 1}) == {"YEAR": 2025, "LIMIT": 1}
    with pytest.raises(ValueError, match="does not have: TYPO"):
        registry.effective_parameters(report, {"TYPO": 1})


def test_an_unknown_report_and_a_duplicate_are_refused(root):
    with pytest.raises(ValueError, match="Unknown report"):
        ReportRegistry(root).report("other")
    (root / "config" / "reports.toml").write_text(ENTRY + ENTRY)
    with pytest.raises(ValueError, match="Duplicate"):
        ReportRegistry(root).reports()


def test_reserved_parameters_are_refused(root):
    (root / "config" / "reports.toml").write_text(ENTRY + 'parameters = {INPUT_ROOT = "x"}\n')
    with pytest.raises(ValueError, match="reserved"):
        ReportRegistry(root).reports()


def test_a_project_can_subclass_the_report_and_the_registry(root):
    @dataclass(frozen=True)
    class GuideReport(Report):
        guide_stem: str = "Guide"

        @property
        def report_files(self):
            return [f"{self.slug}.md", f"{self.guide_stem}.md"]

    class Registry(ReportRegistry):
        report_class = GuideReport

    assert Registry(root).report("example").report_files == ["example.md", "Guide.md"]


@pytest.mark.parametrize("bad", ["", "/a", "../a", "a\\b"])
def test_unsafe_relative_paths(bad):
    with pytest.raises(ValueError):
        relative_path(bad)


def test_names_and_locations():
    assert safe_name("a-1_b") == "a-1_b"
    with pytest.raises(ValueError):
        safe_name("A")
    assert location_path("../data").as_posix() == "../data"
    with pytest.raises(ValueError):
        location_path("/data")


def test_expand_inputs_handles_patterns_and_names_what_is_missing(tmp_path):
    (tmp_path / "a.csv").write_text("x")
    assert expand_inputs(tmp_path, ["*.csv", "a.csv"]) == [tmp_path / "a.csv"]
    with pytest.raises(FileNotFoundError, match="b.csv.*it holds a.csv"):
        expand_inputs(tmp_path, ["b.csv"])


def test_a_project_can_allow_other_slugs(root):
    class Registry(ReportRegistry):
        def check_slug(self, slug):
            safe_name(slug.lower())

    (root / "config" / "reports.toml").write_text(ENTRY.replace('slug = "example"', 'slug = "EXAMPLE"'))
    with pytest.raises(ValueError):
        ReportRegistry(root).reports()
    assert Registry(root).report("example").slug == "EXAMPLE"
