# CivicNotebookTools

Tools for reproducible data notebooks. Experimental: interfaces may still change.

| Module | What it does | Depends on |
| --- | --- | --- |
| `civic_notebook_tools.project` | What reports a project has and where its files live | nothing |
| `civic_notebook_tools.provenance` | What produced a set of files: manifest, sealing, input records, Git state, lock check | `project` |

Both use only the standard library. Reading a notebook's parameter defaults needs the `runner` extra.

Moving from copied template files: [docs/MIGRATING.md](docs/MIGRATING.md).

## Develop

```bash
poetry install
poetry run pytest && poetry run ruff check . && poetry run mypy src
```
