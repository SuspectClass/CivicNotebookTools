# CivicNotebookTools

Tools for reproducible data notebooks. Experimental: interfaces may still change.

| Module | What it does | Depends on |
| --- | --- | --- |
| `civic_notebook_tools.project` | What reports a project has and where its files live | nothing |
| `civic_notebook_tools.provenance` | What produced a set of files: manifest, sealing, input records, Git state, lock check | `project` |
| `civic_notebook_tools.commands` | A command line assembled from independent command groups | nothing |
| `civic_notebook_tools.snapshot` | Capture, review, compare and accept reproducible report snapshots | `commands`, `project`, `provenance` |
| `civic_notebook_tools.storage` | Publish a run and its input data to named locations, fetch them back, and keep their history | `commands`, `project`, `provenance` |
| `civic_notebook_tools.authoring` | What a notebook writes into a report: saved outputs, numbered tables, figures, Markdown templates | `project`, `provenance` |

`project`, `provenance` and `storage` use only the standard library. Reading a notebook's parameter defaults
needs the `runner` extra, and `authoring` needs the `authoring` extra (its table contracts and text
rendering work without it). `snapshot` needs the `snapshot` extra.

The `snapshot` command is `SnapshotCommands`, run with a project's `RegistrySnapshotAdapter`:

```python
class ProjectSnapshotAdapter(RegistrySnapshotAdapter):
    registry_class = Registry

class ProjectSnapshot(SnapshotCommands):
    adapter_class = ProjectSnapshotAdapter

COMMANDS = CommandLine([ProjectSnapshot()])
```

The `publications` and `data` commands are `PublicationCommands` and `DataCommands`, each given a
`PublishingProject`:

```python
class Project(PublishingProject):
    registry_class = Registry    # the project's report registry
    repository = "owner/name"    # on GitHub, for the line that reproduces a publication

PROJECT = Project()
COMMANDS = CommandLine([PublicationCommands(PROJECT), DataCommands(PROJECT)])
```

Locations in local folders need nothing more. Another storage host registers itself with
`storage.locations.register_backend` and `storage.links.folder_link.register`.

Moving from copied template files: see the [migration guide](https://github.com/SuspectClass/ScottDataNotebookTemplate/blob/test/library/docs/MIGRATING.md)
in the template, and [notes on specific projects](docs/consumer-notes.md).

## Develop

```bash
poetry install
poetry run poe enable-hooks   # once per clone: static checks on commit, everything on push
poetry run poe check
```
