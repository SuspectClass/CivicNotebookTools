"""`poe hygiene`, `poe versions` and `poe worktree-remove`."""
from __future__ import annotations

import argparse
from pathlib import Path
import subprocess
import sys

from ..commands.command_line import CommandSet
from ..snapshot.temporary import unusable_tmpdir
from . import worktree_remove
from .hygiene import FORBIDDEN_FOLDERS, hygiene
from .versions import VERSIONED_PACKAGES, VERSIONED_TOOLS, versions


class DevToolCommands(CommandSet):
    """Three top-level commands. A project changes what is checked or listed with the class attributes."""

    name = "hygiene"
    command_names = ("hygiene", "versions", "worktree-remove")
    summaries = {
        "hygiene": "Check that generated or private files are not tracked by Git",
        "versions": "Print the Python, package and tool versions a run depends on",
        "worktree-remove": "Remove a linked Git worktree and its Poetry environment",
    }
    forbidden_folders = FORBIDDEN_FOLDERS
    versioned_packages = VERSIONED_PACKAGES
    versioned_tools = VERSIONED_TOOLS

    def run(self, args: argparse.Namespace) -> int:
        if args.run_command == "worktree-remove":
            return super().run(args)
        if problem := unusable_tmpdir():
            print(f"error: {problem}", file=sys.stderr)
            return 2
        try:
            return super().run(args)
        except (ValueError, OSError, RuntimeError, KeyError, TypeError, subprocess.CalledProcessError) as error:
            print(f"{type(error).__name__}: {error}", file=sys.stderr)
            return 2

    def configure_root(self, parser: argparse.ArgumentParser) -> None:
        parser.add_argument("--project-root", type=Path, default=Path.cwd(),
                            help="Project root (default: the current directory)")

    def configure_hygiene(self, parser):
        self.configure_root(parser)

    def run_hygiene(self, args) -> int:
        hygiene(args.project_root.resolve(), self.forbidden_folders)
        return 0

    def configure_versions(self, parser):
        self.configure_root(parser)

    def run_versions(self, args) -> int:
        found = versions(self.versioned_packages, self.versioned_tools)
        print("\n".join(f"{name}: {value}" for name, value in found.items()))
        return 0

    def configure_worktree_remove(self, parser):
        parser.add_argument("target", metavar="NAME_OR_PATH", help="a folder under .claude/worktrees, or a path")
        parser.add_argument("--force", action="store_true", help="remove even with uncommitted changes")
        parser.add_argument("--delete-branch", action="store_true", help="also run git branch -d on its branch")

    def run_worktree_remove(self, args) -> int:
        try:
            worktree_remove.remove(args.target, Path.cwd(), force=args.force, delete_branch=args.delete_branch)
        except worktree_remove.RefusedError as error:
            print(error, file=sys.stderr)
            return 1
        return 0
