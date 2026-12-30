"""The publication a guide names so readers can reproduce the report: reserved before the first push, then filled in."""

import io
import re

import pytest

from civic_notebook_tools.storage import LocalStorage, guide
from civic_notebook_tools.storage.base import LocationError
from civic_notebook_tools.storage.publication import PUBLICATION, reserve
from test_storage_cli import OFFICIAL, project, run, with_config  # noqa: F401  (project is a fixture)
from test_storage_publication import make_folder


def name_guide_location(config, name):
    text = config.read_text()
    config.write_text(re.sub(r'guide_location = "[^"]*"\n', "", text).replace("[reports.demo]\n", f'[reports.demo]\nguide_location = "{name}"\n'))


def test_a_local_folder_needs_no_reserving_because_its_addresses_are_known(tmp_path):
    storage = LocalStorage(tmp_path / "live")
    assert reserve(storage) is None
    assert storage.stat(PUBLICATION) is None


def test_poe_reserve_on_a_local_folder_is_a_no_op(project, capsys, tmp_path):  # noqa: F811
    assert run(project, "reserve", "--to", "official") == 0
    out = capsys.readouterr().out
    assert "nothing to reserve" in out and "file:///" in out
    assert not (tmp_path / "published" / "official" / PUBLICATION).exists()


# -- finding the address when a run starts ---------------------------------------------------------------------------

def test_a_report_that_names_no_guide_location_has_no_guide_publication(project, tmp_path):  # noqa: F811
    assert guide.guide_publication(project / "config" / "reports.toml", tmp_path, "demo") == ""


def test_the_publication_of_a_local_location_is_its_file_url_even_before_anything_is_pushed(project, tmp_path):  # noqa: F811
    config = with_config(project, OFFICIAL)
    name_guide_location(config, "official")
    reference = guide.guide_publication(config, project, "demo")  # a relative folder is measured from the project root
    assert reference == (tmp_path / "published" / "official").resolve().as_uri() + "/publication.json"


def test_a_guide_location_that_is_not_defined_is_refused(project, tmp_path):  # noqa: F811
    config = project / "config" / "reports.toml"
    name_guide_location(config, "nowhere")
    with pytest.raises(LocationError, match="'nowhere', which is not defined"):
        guide.guide_publication(config, tmp_path, "demo")


def test_a_push_warns_when_the_guide_names_another_publication(project, tmp_path):  # noqa: F811
    from civic_notebook_tools.storage import cli

    named = make_folder(tmp_path / "named", manifest_extra={"parameters": {"REPRODUCE_PUBLICATION": "1Old"}})
    unnamed = make_folder(tmp_path / "unnamed")
    offline = lambda request: io.BytesIO(b"#!/bin/sh")  # noqa: E731
    wrong = cli.reproduce_warnings(named, "", None, project, opener=offline, reference="1New", repository="example/notebook")
    assert ("The report's guide tells readers to reproduce 1Old, which is not the publication just pushed (1New)"
            in wrong)
    assert not any("tells readers" in note for note in cli.reproduce_warnings(named, "", None, project, opener=offline, reference="1Old", repository="example/notebook"))
    assert not any("tells readers" in note for note in cli.reproduce_warnings(unnamed, "", None, project, opener=offline, reference="1New", repository="example/notebook"))
