"""Google Drive as a place to publish to, for `civic_notebook_tools.storage`.

Importing this package registers it: `gdrive:` and drive.google.com folder locations open with
`gdrive.GDriveStorage`, and commands print a link to them. A project enables it by importing it
somewhere every command and notebook goes through (its package `__init__` will do), and names itself
for the messages:

    from civic_notebook_tools import gdrive

    gdrive.enable(PUBLISHING)    # the project's PublishingProject

and takes the sign-in commands as `commands.GoogleDriveCommands`. The Google libraries (the `gdrive`
extra) are imported only when a Drive location is used.
"""
from ..storage.links import folder_link
from ..storage.locations import register_backend
from ..storage.publishing_project import PublishingProject
from . import gdrive
from .gdrive import GDriveStorage, parse_url

__all__ = ["GDriveStorage", "enable", "parse_url"]

register_backend(gdrive, "gdrive", "https")


@folder_link.register
def _(storage: GDriveStorage) -> str | None:
    return f"https://drive.google.com/drive/folders/{storage.folder_id}"


def enable(project: PublishingProject) -> None:
    """Point the setup help for Drive at the README of `project`'s repository.

    Importing this package is what lets locations open; this only adds the link to the messages."""
    gdrive.help_repository = project.repository
