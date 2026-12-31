"""What a project adds to the reproduction module, on top of `storage_project`."""
from civic_notebook_tools.reproduction.commands import ReproductionCommands
from civic_notebook_tools.snapshot.adapter import RegistrySnapshotAdapter
from storage_project import CONFIG, PROJECT, Registry

__all__ = ["CONFIG", "PROJECT", "Reproduction", "SnapshotAdapter", "demo_adapter"]


class SnapshotAdapter(RegistrySnapshotAdapter):
    registry_class = Registry


class Reproduction(ReproductionCommands):
    adapter_class = SnapshotAdapter


def demo_adapter(tmp_path):
    """A snapshot adapter for a small throwaway project with one report, "demo"."""
    root = tmp_path / "code"
    (root / "config").mkdir(parents=True)
    (root / "config" / "reports.toml").write_text(CONFIG)
    return SnapshotAdapter(root, "config/reports.toml", "demo", read_defaults=False)
