"""Files the operating system adds (`.DS_Store`, AppleDouble `._` files) are not part of any run."""

from pathlib import Path

import pytest

from civic_notebook_tools.project.ignore_patterns import IGNORE_PATTERNS, ignored_files, matches_ignore_patterns
from civic_notebook_tools.project.paths import expand_inputs
from civic_notebook_tools.provenance.run_manifest import publish_files, unlisted_files
from civic_notebook_tools.provenance.seal import compare_folder, produced_files


@pytest.mark.parametrize("name", [".DS_Store", "._place_names.csv", "sub/._report.md", "deep/er/.DS_Store", Path("._x")])
def test_the_operating_systems_files_match(name):
    assert matches_ignore_patterns(name)


@pytest.mark.parametrize("name", ["report.md", "sub/t.tsv", "_private.csv", ".gitignore", "a._b", "DS_Store", "notes._"])
def test_a_report_file_does_not_match(name):
    assert not matches_ignore_patterns(name)


def test_the_patterns_are_matched_against_the_name_only():
    assert IGNORE_PATTERNS and not matches_ignore_patterns("._folder/report.md")  # a `._` folder does not hide its files


def make_run(folder: Path) -> None:
    (folder / "sub").mkdir(parents=True)
    (folder / "report.md").write_text("one")
    (folder / "sub" / "t.tsv").write_text("t")
    (folder / "._report.md").write_bytes(b"\x00\x05\x16\x07\x00\x02\x00\x00")  # not text
    (folder / "sub" / "._t.tsv").write_bytes(b"\xb0")
    (folder / ".DS_Store").write_text("junk")


def test_ignored_files_names_what_it_leaves_out(tmp_path):
    make_run(tmp_path)
    assert ignored_files(tmp_path) == [".DS_Store", "._report.md", "sub/._t.tsv"]


def test_a_run_is_sealed_without_them(tmp_path):
    make_run(tmp_path)
    assert set(produced_files(tmp_path)) == {"report.md", "sub/t.tsv"}


def test_publishing_a_run_does_not_copy_them_and_does_not_count_them_as_foreign_files(tmp_path):
    made, destination = tmp_path / "made", tmp_path / "exports"
    make_run(made)
    produced = publish_files(made, destination, None)
    assert set(produced) == {"report.md", "sub/t.tsv"}
    assert sorted(p.relative_to(destination).as_posix() for p in destination.rglob("*") if p.is_file()) == ["report.md", "sub/t.tsv"]
    (destination / "._report.md").write_bytes(b"\x00")  # the Finder writes one next to a copy on a FAT volume
    assert unlisted_files(destination, produced) == []
    (destination / "other.txt").write_text("x")
    assert unlisted_files(destination, produced) == ["other.txt"]


# What runs made before the list, and folders on FAT drives, may still hold.


def test_an_older_manifest_that_lists_one_still_matches_its_folder(tmp_path):
    make_run(tmp_path)
    listed = {**produced_files(tmp_path), "._report.md": "0" * 64}  # sealed when `._` files were counted
    assert compare_folder(tmp_path, {"artifacts": listed}).problems() == []


@pytest.mark.parametrize("pattern", ["*", "**/*", "*.md", "sub/*.tsv"])
def test_an_input_pattern_does_not_read_them(tmp_path, pattern):
    make_run(tmp_path)
    assert not [path for path in expand_inputs(tmp_path, [pattern]) if matches_ignore_patterns(path)]


def test_a_project_can_add_names_to_leave_out(tmp_path):
    make_run(tmp_path)
    (tmp_path / "Thumbs.db").write_text("x")
    ignored = frozenset({*IGNORE_PATTERNS, "Thumbs.db"})
    assert set(produced_files(tmp_path, ignored=ignored)) == {"report.md", "sub/t.tsv"}
    listed = {**produced_files(tmp_path, ignored=ignored), "Thumbs.db": "0" * 64}
    assert compare_folder(tmp_path, {"artifacts": listed}, ignored=ignored).problems() == []
