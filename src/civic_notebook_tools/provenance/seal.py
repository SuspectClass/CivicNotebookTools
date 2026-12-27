"""Seal a run's exports: write the manifest that says what is in them and what made them.

A runner calls `Sealer.seal` as the last step of every run, so every run produces a sealed folder.
The manifest is written last, over what the run left in the exports, and lists every file with its
hash. It holds no absolute paths, so it describes the run, not the machine: with the commit,
lockfile, interpreter, Pandoc, parameters and input hashes another person can rerun it.

A run that fails keeps the earlier manifest and marks it failed; anything that writes into a
sealed folder afterwards should call `run_manifest.mark_mixed`.

Subclass `Sealer` to add fields (`extra_fields`) or to change which files count (`ignored_names`).
"""

from __future__ import annotations

import platform
import sys
import uuid
from dataclasses import asdict, dataclass, is_dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ..project.ignore_patterns import IGNORE_PATTERNS, ignored_files, matches_ignore_patterns
from ..project.paths import relative_path
from .lockcheck import require_locked_environment
from .run_manifest import COMPLETE, FAILED_DIR, MANIFEST_FILE, RUN, SCHEMA_VERSION, UNSEALED, file_digest, read_manifest, write_manifest
from .unredacted import unredacted_inputs

IGNORED = frozenset(IGNORE_PATTERNS)  # patterns matched against a file's name


def produced_files(directory: Path, *, ignored: frozenset[str] = IGNORED) -> dict[str, str]:
    """Every file in the folder except the manifest itself, as ``{relative name: sha256}``."""
    return {path.relative_to(directory).as_posix(): file_digest(path)
            for path in sorted(directory.rglob("*"))
            if path.is_file() and not matches_ignore_patterns(path, ignored) and path.name != MANIFEST_FILE
            and FAILED_DIR not in path.relative_to(directory).parts}


@dataclass(frozen=True)
class FolderDifferences:
    """How a folder, read now, differs from the files its manifest lists."""

    missing: list[str]  # listed, but not in the folder
    unlisted: list[str]  # in the folder, but not listed
    changed: list[str]  # listed and present, but with different content

    def problems(self) -> list[str]:
        return ([f"missing: {name}" for name in self.missing]
                + [f"not listed in the manifest: {name}" for name in self.unlisted]
                + [f"changed since it was hashed: {name}" for name in self.changed])


def compare_folder(folder: Path, manifest: dict, *, ignored: frozenset[str] = IGNORED) -> FolderDifferences:
    """Read the folder now and compare it with the `artifacts` of `manifest`.

    A manifest's status cannot be kept true after it is written: something that writes into
    the exports directly (a notebook cell run in JupyterLab) cannot call `mark_mixed`. So it is
    checked when it is relied on, here after a run has copied its files into the exports. The
    answer is true at the moment it is given; a folder can change afterwards.
    """
    listed = {name: digest for name, digest in (manifest.get("artifacts") or {}).items()
              if not matches_ignore_patterns(name, ignored)}  # a run sealed by earlier code may list one
    present = produced_files(folder, ignored=ignored)
    return FolderDifferences(
        missing=sorted(set(listed) - set(present)),
        unlisted=sorted(set(present) - set(listed)),
        changed=sorted(name for name in set(listed) & set(present) if listed[name] != present[name]))


def absolute_paths(value: object, path: str = "") -> list[str]:
    """Where in a manifest a value looks like an absolute path (it would describe one machine)."""
    if isinstance(value, dict):  # file names are keys, so they are checked as well as values
        return [found for key, item in value.items()
                for found in [*absolute_paths(key, f"{path}/{key}"), *absolute_paths(item, f"{path}/{key}")]]
    if isinstance(value, list):
        return [found for index, item in enumerate(value) for found in absolute_paths(item, f"{path}/{index}")]
    return [path] if isinstance(value, str) and (value.startswith("/") or value[1:3] == ":\\") else []


def new_run_id() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ") + "-" + uuid.uuid4().hex[:10]


class PublishNotFinished(RuntimeError):
    """A run was replacing the folder's files and did not finish: they may be part old, part new."""


@dataclass(frozen=True)
class Run:
    """What the runner knows about the run being sealed."""

    root: Path  # the project root, which holds poetry.lock
    input_root: Path
    report: Any  # the report's registry entry; a dataclass is recorded field by field
    report_config: str
    parameters: dict  # what was injected into the notebook
    git: dict  # the state the run started from (`git_provenance.git_state`), not what it is when it ends
    pandoc: str | None
    check_lock: bool = True


class Sealer:
    """Writes the manifest of a finished run."""

    ignored_names = IGNORED  # name patterns of files that are not part of a run

    def recorded_inputs(self, exports: Path) -> dict[str, str]:
        """The inputs the notebook recorded in its partial manifest: ``{relative name: sha256}``."""
        partial = read_manifest(exports)
        recorded = partial.get("inputs") if partial and partial.get("status") == UNSEALED else None
        if not recorded:
            raise RuntimeError("The notebook recorded no input files. Read them through InputFiles "
                               "(civic_notebook_tools.provenance.input_files), so the manifest can say what the run used.")
        if not isinstance(recorded, dict) or not all(isinstance(digest, str) and len(digest) == 64 for digest in recorded.values()):
            raise ValueError("The notebook's record of its inputs is malformed")
        for name in recorded:
            relative_path(name)
        return dict(sorted(recorded.items()))

    def extra_fields(self, run: Run, inputs: dict[str, str]) -> dict:
        """More manifest fields for a project. They may not replace the standard ones."""
        return {}

    def seal(self, run: Run, exports: Path) -> dict:
        """Write ``manifest.json`` into `exports`, the exports of `run`, and return it.

        The inputs are the files the notebook recorded as it read them (`input_files.InputFiles`),
        found in the partial manifest it left in `exports`; nothing else is taken from that file.

        The status is `complete` on the understanding that the runner started with empty exports, so
        the folder holds exactly this run's files. It does not stay `complete` for the folder's life:
        publishing into a folder that holds other files writes `mixed`, a later writer calls
        `mark_mixed`, and a failed or interrupted run marks the manifest failed.
        """
        inputs = run.input_root.resolve()
        recorded = self.recorded_inputs(exports)
        input_files = [inputs / name for name in recorded]
        lock = run.root / "poetry.lock"
        report = asdict(run.report) if is_dataclass(run.report) and not isinstance(run.report, type) else dict(run.report)
        manifest = {
            "schema_version": SCHEMA_VERSION, "kind": RUN,
            "run_id": new_run_id(),
            "created_at": datetime.now(timezone.utc).isoformat(),
            "status": COMPLETE,
            "report_id": report["id"], "report_config": run.report_config, "report_contract": report,
            "parameters": run.parameters,
            "inputs": recorded,
            # Inputs under a directory marked .unredacted, so a step that publishes can refuse a run that has any.
            "unredacted_inputs": unredacted_inputs(input_files, relative_to=inputs),
            "git": run.git,
            "lock_sha256": file_digest(lock) if lock.is_file() else None,
            "environment_matches_lock": require_locked_environment(run.root) if run.check_lock else None,
            "python": sys.version, "platform": platform.platform(),
            "pandoc": run.pandoc,
            "artifacts": produced_files(exports, ignored=self.ignored_names),
        }
        extra = self.extra_fields(run, recorded)
        if clashes := sorted(set(extra) & set(manifest)):
            raise ValueError(f"extra_fields may not replace standard manifest fields: {', '.join(clashes)}")
        manifest.update(extra)
        if left_out := ignored_files(exports, self.ignored_names):
            print(f"Not part of the run (see ignore_patterns.py), so not listed: {', '.join(left_out)}")
        if found := absolute_paths(manifest):
            raise ValueError("The manifest would record absolute paths: " + ", ".join(found))
        write_manifest(exports, manifest)
        return manifest
