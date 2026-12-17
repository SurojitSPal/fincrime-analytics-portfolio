import os
import shutil
import sys

import pytest

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if REPO not in sys.path:
    sys.path.insert(0, REPO)

FIXTURE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "argus_snapshot")
# The snapshot predates the STR drafter, so it is checked against its own profile, not the live one.
SYSTEMS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures", "systems")
OWNER, REVIEWER = "Surojit S Pal", "Model Risk Reviewer (fictional)"


@pytest.fixture
def repo_copy(tmp_path):
    dst = tmp_path / "repo"
    shutil.copytree(FIXTURE, dst, ignore=shutil.ignore_patterns("__pycache__"))
    return str(dst)


@pytest.fixture
def ws(tmp_path, repo_copy):
    from aegis.workspace import Workspace
    return Workspace(str(tmp_path / "home"), repo_copy, systems_dir=SYSTEMS)


@pytest.fixture(scope="session")
def full_run(tmp_path_factory):
    """One complete no-model run on a copy of the Argus snapshot, shared by read-only tests."""
    from aegis.pipeline import run_system
    from aegis.workspace import Workspace
    base = tmp_path_factory.mktemp("full")
    shutil.copytree(FIXTURE, base / "repo", ignore=shutil.ignore_patterns("__pycache__"))
    w = Workspace(str(base / "home"), str(base / "repo"), systems_dir=SYSTEMS)
    return w, run_system(w, "argus")
