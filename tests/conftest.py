import os

import pytest

from export_project import executed, report  # noqa: F401 (fixtures of the export tests)

# Git sets these for the hooks it runs, pre-push from a linked worktree among them. Inherited here, they
# would point the tests' Git commands at the real repository instead of their temporary ones.
for _name in ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE", "GIT_OBJECT_DIRECTORY", "GIT_PREFIX"):
    os.environ.pop(_name, None)


@pytest.fixture
def adapter(tmp_path):
    from reproduction_project import demo_adapter

    return demo_adapter(tmp_path)
