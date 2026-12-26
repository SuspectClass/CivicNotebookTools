import nbformat
import pytest

from civic_notebook_tools.authoring import deferred_markdown
from civic_notebook_tools.authoring.report_display import MIME, deferred_markdown as publish


def slot(name="summary", *tags, source="{value}", cell_type="markdown"):
    metadata = {"tags": [f"deferred-markdown:{name}", *tags]}
    return (nbformat.v4.new_markdown_cell if cell_type == "markdown" else nbformat.v4.new_code_cell)(source, metadata=metadata)


def value(name="summary", text="Final text"):
    cell = nbformat.v4.new_code_cell("deferred_markdown(...)", execution_count=1)
    cell.outputs = [nbformat.v4.new_output("display_data", data={MIME: {"kind": "deferred", "name": name, "text": text}})]
    return cell


def notebook(*cells):
    return nbformat.v4.new_notebook(cells=list(cells))


def test_a_cell_is_a_slot_only_with_one_tag_on_a_visible_markdown_cell():
    assert deferred_markdown.slot_name(nbformat.v4.new_markdown_cell("plain")) is None
    assert deferred_markdown.slot_name(slot()) == "summary"
    assert deferred_markdown.slot_name(slot("summary", "markdown-template:summary")) == "summary"  # may double as the template
    for bad in (slot(cell_type="code"), slot("a", "deferred-markdown:b"), slot("summary", "report_internal"),
                nbformat.v4.new_markdown_cell("x", metadata={"tags": ["deferred-markdown:"]})):
        with pytest.raises(ValueError, match="one Markdown cell with one slot tag"):
            deferred_markdown.slot_name(bad)


def test_every_slot_needs_exactly_one_value_and_every_value_a_slot():
    assert deferred_markdown.resolve(notebook(slot(), value())) == {"summary": "Final text"}
    with pytest.raises(ValueError, match=r"Missing final Markdown for \['summary'\]"):
        deferred_markdown.resolve(notebook(slot()))
    with pytest.raises(ValueError, match=r"no source slot: \['summary'\]"):
        deferred_markdown.resolve(notebook(value()))
    with pytest.raises(ValueError, match="Duplicate deferred Markdown value: summary"):
        deferred_markdown.resolve(notebook(slot(), value(), value()))
    with pytest.raises(ValueError, match="Duplicate deferred-markdown slot: summary"):
        deferred_markdown.resolve(notebook(slot(), slot(), value()))
    with pytest.raises(ValueError, match="must be a string"):
        deferred_markdown.resolve(notebook(slot(), value(text=None)))


def test_deferred_markdown_publishes_a_deferred_payload_with_a_preview(monkeypatch):
    seen = []
    monkeypatch.setattr("civic_notebook_tools.authoring.report_display.emit", lambda payload, **kwargs: seen.append((payload, kwargs)))
    publish("Final", "summary")
    publish("", "off")
    assert seen == [({"kind": "deferred", "name": "summary", "text": "Final"}, {"text/markdown": "Final"}),
                    ({"kind": "deferred", "name": "off", "text": ""}, {})]
    with pytest.raises(ValueError):
        publish("x", "Not A Name")
