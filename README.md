# CivicNotebookTools

Tools for reproducible data notebooks. Experimental: interfaces may still change.

| Module | What it does | Depends on |
| --- | --- | --- |
| `civic_notebook_tools.project` | What reports a project has and where its files live | nothing |
| `civic_notebook_tools.provenance` | What produced a set of files: manifest, sealing, input records, Git state, lock check | `project` |
| `civic_notebook_tools.commands` | A command line assembled from independent command groups | nothing |
| `civic_notebook_tools.snapshot` | Capture, review, compare and accept reproducible report snapshots | `commands`, `project`, `provenance` |
| `civic_notebook_tools.storage` | Publish a run and its input data to named locations, fetch them back, and keep their history | `commands`, `project`, `provenance` |
| `civic_notebook_tools.reproduction` | Compare a published run with a rerun, rerun it from its code and data, and publish with those checks | `commands`, `project`, `provenance`, `snapshot`, `storage` |
| `civic_notebook_tools.runner` | Run reports into their exports, and delete them | `commands`, `project`, `provenance`, `snapshot`, `storage` |
| `civic_notebook_tools.notebooks` | Notebook working copies, syncing them, JupyterLab and VS Code settings | `commands`, `project`, `snapshot` |
| `civic_notebook_tools.devtools` | Tracked-file hygiene, tool versions, removing worktrees | `commands`, `snapshot` |
| `civic_notebook_tools.gdrive` | Google Drive as a place to publish to, and the sign-in commands | `commands`, `storage` |
| `civic_notebook_tools.authoring` | What a notebook writes into a report: saved outputs, numbered tables, figures, Markdown templates | `project`, `provenance` |
| `civic_notebook_tools.export` | Write a report as Markdown and Word files, with a data and methods guide | `authoring`, `project`, `provenance` |

`project`, `provenance`, `storage` and `devtools` use only the standard library. `notebooks` needs the
`notebooks` extra (and the project supplies JupyterLab). Reading a notebook's parameter defaults
needs the `runner` extra, and `authoring` needs the `authoring` extra (its table contracts and text
rendering work without it). `export` needs the `export` extra, and Pandoc for Word files. `snapshot` needs the `snapshot` extra, and `gdrive` needs the `gdrive`
extra to connect to Google. `reproduction` and `runner` need what `snapshot` does.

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

Google Drive is one such host. Importing `civic_notebook_tools.gdrive` registers it, so import it
somewhere every command and notebook goes through (the project's package `__init__` will do):

```python
from civic_notebook_tools import gdrive

PROJECT = Project()
gdrive.enable(PROJECT)    # the setup help links to the README of PROJECT.repository
```

The `gdrive-login` and `gdrive-token` commands are `GoogleDriveCommands(PROJECT)`, from
`civic_notebook_tools.gdrive.commands`. Each person's sign-in is kept in `~/.config/notebook-project`
(`NOTEBOOK_PROJECT_CONFIG_DIR` changes the folder).

The `execute` and `clean-exports` commands are `RunCommands`. They run reports with a `Runner`, and
`RunnerPublishingProject` uses the same one for `reproduce` and `build-and-publish`:

```python
class ProjectRunner(Runner):
    adapter_class = ProjectSnapshotAdapter   # override Runner's methods for what a project does differently

class ProjectRun(RunCommands):
    runner_class = ProjectRunner

class Project(RunnerPublishingProject):
    registry_class = Registry

    def runner(self):
        return ProjectRunner(self.code_root, self.config)

COMMANDS = CommandLine([..., ProjectRun()])
```

The `compare-exports`, `reproduce`, `checkout-run`, `build-and-publish` and `reproduce-published` commands
are `ReproductionCommands`:

```python
class ProjectReproduction(ReproductionCommands):
    adapter_class = ProjectSnapshotAdapter

COMMANDS = CommandLine([..., ProjectReproduction(PROJECT, publications=PUBLICATIONS, data=DATA)])
COMMANDS.run_group("reproduce", [folder])   # one command on its own, as a task named after it runs it
```

The hosted reproduce script runs `poetry run poe reproduce <folder>` in a clone, so keep a task of that name.

The `materialize`, `sync`, `notebook` and `vscode` commands are `NotebookCommands`, and `hygiene`, `versions`
and `worktree-remove` are `DevToolCommands`:

```python
class ProjectNotebooks(NotebookCommands):
    registry_class = Registry

COMMANDS = CommandLine([..., ProjectNotebooks(), DevToolCommands()])
```

Arguments that `notebook` does not know go to JupyterLab, when the command is run by name (`run_group`).

A report written as Markdown and Word files is an `export.report.DocumentReport`. A project's registry
subclasses `DocumentReportRegistry`, and its notebooks write their report with an `InteractiveReport`:

```python
class Registry(DocumentReportRegistry):
    report_class = MyReport    # a DocumentReport subclass

class ProjectInteractiveReport(InteractiveReport):
    registry_class = Registry  # override `export_documents` to change the files or their layout
```

Moving from copied template files: see the [migration guide](https://github.com/SuspectClass/ScottDataNotebookTemplate/blob/test/library/docs/MIGRATING.md)
in the template, and [notes on specific projects](docs/consumer-notes.md).

## Develop

```bash
poetry install
poetry run poe enable-hooks   # once per clone: static checks on commit, everything on push
poetry run poe check
```
