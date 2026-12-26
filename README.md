# CivicNotebookTools

Tools for reproducible data notebooks. Experimental: interfaces may still change.

| Module | What it does | Depends on |
| --- | --- | --- |
| `civic_notebook_tools.project` | What reports a project has and where its files live | nothing |
| `civic_notebook_tools.provenance` | What produced a set of files: manifest, sealing, input records, Git state, lock check | `project` |
| `civic_notebook_tools.authoring` | What a notebook writes into a report: saved outputs, numbered tables, figures, Markdown templates | `project`, `provenance` |

`project` and `provenance` use only the standard library. Reading a notebook's parameter defaults
needs the `runner` extra, and `authoring` needs the `authoring` extra (its table contracts and text
rendering work without it).

Moving from copied template files: see the [migration guide](https://github.com/SuspectClass/ScottDataNotebookTemplate/blob/test/library/docs/MIGRATING.md)
in the template, and [notes on specific projects](docs/consumer-notes.md).

## Develop

```bash
poetry install
poetry run poe enable-hooks   # once per clone: static checks on commit, everything on push
poetry run poe check
```
