"""The one line that reproduces a publication from nothing.

The script is `scripts/bootstrap.sh` in the project's own GitHub repository (`owner/name`, see
`PublishingProject.repository`), served at a tag or commit, so the address says where it came from. It is given that
same ref (to fetch `scripts/bootstrap.py` at) and where the publication is.
"""

from __future__ import annotations


def script_url(repository: str, ref: str) -> str:
    return f"https://raw.githubusercontent.com/{repository}/{ref}/scripts/bootstrap.sh"


def command(repository: str, ref: str, reference: str) -> str:
    """The line for the publication `reference` names (see `Storage.reference`), with the code at `ref`."""
    return f"curl -fsSL '{script_url(repository, ref)}' | sh -s -- {ref} '{reference}'"
