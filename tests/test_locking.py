"""Locking a publication's files (storage/locking.py): a place that cannot lock them."""
import pytest

from civic_notebook_tools.storage import StorageError
from civic_notebook_tools.storage.locking import can_lock, set_locks, unlocked
from civic_notebook_tools.storage.local import LocalStorage


def test_a_place_that_cannot_lock_has_nothing_to_report_and_refuses_the_command(tmp_path):
    local = LocalStorage(tmp_path / "out")
    assert not can_lock(local) and unlocked(local) == []
    with pytest.raises(StorageError, match="cannot lock"):
        set_locks(local, True)
