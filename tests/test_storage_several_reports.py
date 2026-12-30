"""A project with a second report: publishing does not pick one, and a guide does not name another's."""
import json

import pytest

from civic_notebook_tools.storage.base import LocationError, StorageError
from civic_notebook_tools.storage.cli import report_settings
from civic_notebook_tools.storage.guide import guide_publication
from storage_project import CONFIG, PROJECT

SECOND = '''
[reports.turnout]
source = "notebooks/turnout.py"
slug = "turnout"
title = "Turnout"
input_root = "examples/data"
required_templates = []
'''


@pytest.fixture
def project(tmp_path):
    root = tmp_path / "code"
    (root / "config").mkdir(parents=True)
    (root / "config" / "reports.toml").write_text(CONFIG + SECOND)
    return root


def test_publishing_does_not_pick_a_report_when_there_are_several(project):
    bound = PROJECT.at(project)
    with pytest.raises(StorageError, match="Which report.*demo, turnout"):
        report_settings(bound, None)
    assert report_settings(bound, "turnout") == ("turnout", project.resolve() / "exports" / "turnout")


def publish_by_hand(project, report_id):
    """A location that does not say which report it holds, with a publication of `report_id` in it."""
    folder = project / "published" / "shared"
    folder.mkdir(parents=True)
    (folder / "manifest.json").write_text(json.dumps({"report_id": report_id}))
    (folder / "publication.json").write_text("{}")
    config = project / "config" / "reports.toml"
    config.write_text(config.read_text().replace("[reports.turnout]", '[reports.turnout]\nguide_location = "shared"')
                      + '\n[locations.shared]\nurl = "published/shared"\nmode = "update"\n')
    return config


def test_a_guide_does_not_link_to_another_reports_publication(project):
    config = publish_by_hand(project, "demo")
    with pytest.raises(LocationError, match="holds a publication of the report 'demo'"):
        guide_publication(config, project, "turnout")


def test_a_guide_may_link_where_a_renamed_report_published_under_its_old_id(project):
    config = publish_by_hand(project, "an-earlier-id")
    assert guide_publication(config, project, "turnout").endswith("publication.json")
