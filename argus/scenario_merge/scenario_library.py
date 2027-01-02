"""Loads the Argus TM scenario library (200 scenarios) and its alert engine, unchanged.

The add-on never edits the library. It uses a frozen copy of three files in vendor/tm_library/
(scenarios.py, engine.py, world.py, copied on 28 Dec 2026 from argus/tm_alerts). Using a frozen copy means
the merge result can always be rebuilt exactly. check_drift() says whether the library has changed since,
so you know when to rebuild.
"""
from __future__ import annotations

import hashlib
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
VENDOR = HERE / "vendor" / "tm_library"
LIVE = HERE.parent / "tm_alerts"            # where the TM alerts demo sits in the repo (argus/tm_alerts)

if str(VENDOR) not in sys.path:
    sys.path.insert(0, str(VENDOR))

import engine as E   # noqa: E402  alert engine (vendor copy)
import scenarios as S  # noqa: E402  200 scenarios (vendor copy)
import world as W    # noqa: E402  fictional-bank helpers (vendor copy)

FILES = ("scenarios.py", "engine.py")
VENDOR_SHA256 = {  # fingerprints of the frozen copy, so a test can prove it was never edited
    "scenarios.py": "b83c2d6713655f0c398006c1c5ef56d7d5f4365b41471ec65e5da0d0a50c46e6",
    "engine.py": "997accfde797cf9ebd8f462b302248141d90ae67669f8bdd8dea6da979578ac2",
    "world.py": "d67835e264e0701c875c5352f98c6b88e7e6e2bbf9cdfb54bdcf91494a705191",
}


def _sha(p: Path) -> str:
    """SHA-256 of the file with Unix line endings, so a Windows checkout (CRLF) gives the same fingerprint."""
    return hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def check_drift() -> str:
    """'same', 'changed' (library edited since the copy: rebuild) or 'not found' (argus/tm_alerts not beside this folder)."""
    if not all((LIVE / f).exists() for f in FILES):
        return "not found"
    return "same" if all(_sha(LIVE / f) == _sha(VENDOR / f) for f in FILES) else "changed"


def catalogue() -> list[dict]:
    return S.catalogue()
