"""The `snapshot` command with the tests' adapter."""
from civic_notebook_tools.snapshot.cli import SnapshotCommands

from snapshot_project import SnapshotAdapter


class ProjectSnapshot(SnapshotCommands):
    adapter_class = SnapshotAdapter


def main(argv=None):
    return ProjectSnapshot().main(argv)
