# Notes on migrating specific projects

Use with the [general migration guide](https://github.com/SuspectClass/ScottDataNotebookTemplate/blob/test/library/docs/MIGRATING.md).

These come from reading the code. **Neither project has been migrated or tested.**

**DeportationData**

- Keep the data paths in `config.py`; replace the appended registry code with a `Registry` subclass
  that overrides `check_slug` (upper-case slugs).
- `project_snapshot.py` swaps the adapter class while the command runs: set
  `SnapshotCommands.adapter_class` instead, and name the guide files in `report_files_for`.
  `project_cli.py` swaps it for runs, which stays until the runner moves into the library.
- The `input_sources` work can use `Sealer.extra_fields`.

**FlockData**

- Its reports are declared by the notebook and have `output_dir` rather than `slug` and
  `output_root`. Expect to override `make_report` and `output_directory`, with its own `Report`.
- `project_root.py` differs from `project.worktree`: it measures every relative location from the
  main checkout, does not run Git, and has `shared_file`. **The library has no equivalent**, so keep
  it for now.
- Its copies under `template_snapshot/` import `..git_provenance`; change those too.
- Its snapshot adapter is its own: keep it as a `SnapshotBase` subclass and set it as
  `SnapshotCommands.adapter_class`. Its cell timeout is `execution_timeout`; the library's is
  `timeout`.
- Its manifest will gain `report_contract` and `platform` when it uses `Sealer`.

## Personal settings

The untracked `config/reports.local.toml` overrides `[snapshot]` key by key (the registry adapter reads it),
except `png`, `tsv` and `ignore_tsv_columns`. A worktree without its own copy uses the main checkout's.
An adapter that subclasses `SnapshotBase` directly gets this from `project.local_config.table`.
