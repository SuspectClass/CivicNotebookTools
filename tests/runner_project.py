"""A small project whose report the shared runner can run, with the kernel stood in for by the tests."""
from dataclasses import dataclass
from pathlib import Path
import shutil

from civic_notebook_tools.project.registry import Report, ReportRegistry
from civic_notebook_tools.runner.commands import RunCommands
from civic_notebook_tools.runner.publishing import RunnerPublishingProject
from civic_notebook_tools.runner.runner import Runner
from civic_notebook_tools.snapshot.adapter import RegistrySnapshotAdapter

CONFIG = """
[reports.demo]
source = "notebooks/demo.py"
slug = "demo"
title = "Demo"
input_root = "inputs"
"""

NOTEBOOK = '''# %% tags=["parameters"]
INPUT_ROOT = None
OUTPUT_ROOT = "exports/demo"
AUTOMATED_RUN = False
YEAR = 2025
REPRODUCE_PUBLICATION = ""
'''


@dataclass(frozen=True, kw_only=True)
class DemoReport(Report):
    slug: str

    @property
    def report_files(self):
        return [f"{self.slug}.md"]


class Registry(ReportRegistry):
    report_class = DemoReport


class Adapter(RegistrySnapshotAdapter):
    registry_class = Registry


class DemoRunner(Runner):
    adapter_class = Adapter


class Commands(RunCommands):
    runner_class = DemoRunner


class Project(RunnerPublishingProject):
    registry_class = Registry

    def runner(self):
        return DemoRunner(self.code_root, self.config)


def make_runner_project(root: Path) -> Path:
    """Write the project into `root`, with the repository's own lockfile so runs match the environment."""
    repository = Path(__file__).resolve().parents[1]
    for name, text in (("config/reports.toml", CONFIG), ("notebooks/demo.py", NOTEBOOK), ("inputs/a.csv", "x\n1\n")):
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text)
    for name in ("pyproject.toml", "poetry.lock"):
        shutil.copy2(repository / name, root / name)
    return root
