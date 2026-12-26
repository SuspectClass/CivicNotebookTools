# Agent instructions

CivicNotebookTools holds tools for reproducible data notebooks, taken from
[ScottDataNotebookTemplate](https://github.com/SuspectClass/ScottDataNotebookTemplate) and projects
cloned from it. Interfaces are still changing.

## Design

- Each module under `src/civic_notebook_tools/` can be used on its own and could move to its own
  repository later. Dependencies point one way; `tests/test_boundaries.py` lists the allowed ones.
  Update that list deliberately, not to make a test pass.
- A module's name says what it does. Do not add a catch-all such as `core` or `utils`.
- Projects customize by subclassing. Design base classes for that: put only what the library itself
  uses in them, and do not construct a class by name deep inside an operation where a subclass
  cannot replace it.
- Connect modules that should not depend on each other through a method a project can override.
- Default behavior matches the template's.
- The base install has no third-party dependencies. Put one that a feature needs in an optional
  extra, and import it only where it is used.
- Keep it simple. Add an override point or option when a project needs it.

## Bringing code over

- Copy, then generalize; never reimplement a tool from a description. First commit a verbatim copy,
  with the source repository, commit and file paths in the message. Generalize and add tests in
  separate commits.
- Source projects are read-only.
- This repository is public. Private names, paths, data and domain assumptions must not appear in
  code, tests or commit messages. Keep example data synthetic.
- Keep every feature of what you copy, or say what is missing and ask.
- After factoring a function out of the template into this library, or changing one already moved,
  check that it does not change the generated report unexpectedly. CI here cannot tell: compare a
  snapshot from before with one from after in the template, as its `AGENTS.md` describes, and give
  the result in the template pull request.

## Changing things

- Ask before changing an existing interface or behavior.
- Run `poetry run poe check` before handing over. Do not add a formatter or broaden the lint or type
  rules incidentally.
- The template pins a commit of this repository, so merge pull requests with a merge commit, not a
  squash.
- When an interface changes, update the template's `docs/MIGRATING.md` and `docs/FEATURES.md` in a
  matching pull request there.
