"""Find the shared agent layer (agentcore, built with AEGIS).

Order: the THEMIS_AGENTCORE environment variable (folder that CONTAINS
agentcore/), then any parent folder of this file that holds agentcore/
(the portfolio repo keeps it at the top level), then the build copy.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

_CANDIDATES = []
if os.environ.get("THEMIS_AGENTCORE"):
    _CANDIDATES.append(Path(os.environ["THEMIS_AGENTCORE"]))
_CANDIDATES += list(Path(__file__).resolve().parents)
_CANDIDATES.append(Path("/mnt/project-files/aegis/repo"))

for base in _CANDIDATES:
    if (base / "agentcore" / "__init__.py").exists():
        if str(base) not in sys.path:
            sys.path.insert(0, str(base))
        break
else:  # pragma: no cover
    raise ImportError("agentcore (the shared agent layer) not found. Set THEMIS_AGENTCORE to the folder "
                      "that contains agentcore/.")

import agentcore  # noqa: E402,F401
