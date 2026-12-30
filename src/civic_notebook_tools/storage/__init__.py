"""Copy report inputs and outputs to and from named storage hosts, with version history.

A project takes the commands as `cli.PublicationCommands` and `data_cli.DataCommands`, each given one
`publishing_project.PublishingProject`. Local folders are built in; another host registers itself with
`locations.register_backend` and `links.folder_link.register`, so this module never imports it.
"""

from .base import (
    Entry,
    InvalidPath,
    NotFound,
    Storage,
    StorageError,
    Version,
    VersioningUnsupported,
)
from .local import LocalStorage
from .publication import (
    MANIFEST,
    PUBLICATION,
    PublishError,
    PublishResult,
    RollbackResult,
    history,
    plan_folder,
    publish,
    read_publication,
    rollback,
    verify,
)

__all__ = [
    "Entry", "InvalidPath", "LocalStorage", "MANIFEST", "NotFound", "PUBLICATION", "PublishError",
    "PublishResult", "RollbackResult", "Storage", "StorageError", "Version", "VersioningUnsupported",
    "history", "plan_folder", "publish", "read_publication", "rollback", "verify",
]
