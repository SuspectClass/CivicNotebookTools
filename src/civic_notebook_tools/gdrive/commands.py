"""`poe gdrive-login` and `poe gdrive-token`: sign in to Google Drive, and print a token for the sign-in."""
import argparse

from ..commands.command_line import CommandGroup
from ..storage.publishing_project import PublishingProject
from . import enable, gdrive_google


class GoogleDriveCommands(CommandGroup):
    """Two top-level commands: `gdrive-login`, and `gdrive-token`, which is `gdrive-login --print-token`."""

    name = "gdrive-login"
    summary = "Sign in to Google Drive (once; --write to publish; needs `poetry install --with storage`)"
    token_summary = "Print a short-lived Google access token for the saved sign-in (needs `poe gdrive-login`)"
    description = gdrive_google.__doc__

    def __init__(self, project: PublishingProject):
        self.project = project
        enable(project)

    def configure(self, parser: argparse.ArgumentParser) -> None:
        gdrive_google.add_arguments(parser)

    def add_commands(self, commands) -> None:
        super().add_commands(commands)
        token = commands.add_parser("gdrive-token", help=self.token_summary, **self.parser_options())
        self.configure(token)
        token.set_defaults(group=self, print_token=True)

    def run(self, args: argparse.Namespace) -> int:
        return gdrive_google.run(args)
