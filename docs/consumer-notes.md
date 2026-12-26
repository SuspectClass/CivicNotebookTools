# Notes on migrating specific projects

Use with the [general migration guide](https://github.com/SuspectClass/ScottDataNotebookTemplate/blob/test/library/docs/MIGRATING.md).

These come from reading the code. **Neither project has been migrated or tested.**

**DeportationData**

- Keep the data paths in `config.py`; replace the appended registry code with a `Registry` subclass
  that overrides `check_slug` (upper-case slugs).
- `project_cli.py` and `project_snapshot.py` swap the adapter class at runtime. That stays until the
  runner and snapshots move into the library.
- The `input_sources` work can use `Sealer.extra_fields`.

**FlockData**

- Its reports are declared by the notebook and have `output_dir` rather than `slug` and
  `output_root`. Expect to override `make_report` and `output_directory`, with its own `Report`.
- `project_root.py` differs from `project.worktree`: it measures every relative location from the
  main checkout, does not run Git, and has `shared_file`. **The library has no equivalent**, so keep
  it for now.
- Its copies under `template_snapshot/` import `..git_provenance`; change those too.
- Its manifest will gain `report_contract` and `platform` when it uses `Sealer`.
