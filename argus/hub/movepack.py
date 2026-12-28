"""Move pack: carry this laptop's own Argus records to a new laptop in one zip file.

What goes in: only the record folders and files listed in KEEP (sign-off trails, review decisions, desk states,
Hub settings). Everything else comes from GitHub on the new laptop.

What never goes in, whatever folder it sits in:
  - spreadsheets and data tables (.xlsx, .xlsm, .xls, .parquet, .pbix)
  - the dashboard's upload copies (argus/dashboard/excel_cache) and any path that looks like real or raw data
So a real NCRP export cannot travel in a move pack by mistake. Real exports are moved by hand, and only to a laptop the
bank allows for them.

Restore checks every entry against the same rules before it writes anything, keeps a backup of each file it replaces,
and never writes outside the project folder.
"""
from __future__ import annotations

import io
import json
import zipfile
from datetime import datetime
from pathlib import Path, PurePosixPath

from parts import HERE, REPO

PACKS = HERE / "local" / "move_packs"
BACKUPS = HERE / "local" / "restore_backups"
KEEP = [                                          # relative to the repo root; a folder ends with "/"
    "aegis_data/",
    "themis/reports/",
    "argus/scenario_lab/governance_outbox/",
    "argus/scenario_lab/dispositions/",
    "argus/scenario_lab/str_drafts/",
    "argus/scenario_lab/memo_packs/",
    "argus/scenario_lab/qc/",
    "argus/screening/data/review_log.csv",
    "argus/screening/config/threshold_log.csv",
    "argus/triage_agent/state/",
    "argus/lea_desk/state/",
    "argus/lea_desk/exports/",
    "argus/tm_alerts/state/",
    "argus/tm_alerts/exports/",
    "argus/tm_alerts/reports/",
    "argus/command_center/state/",
    "argus/hub/local/settings.json",
]
BLOCKED_EXT = {".xlsx", ".xlsm", ".xls", ".xlsb", ".parquet", ".pbix", ".zip", ".gz", ".7z", ".rar"}
BLOCKED_WORDS = ("excel_cache", "ncrp", "cfcfrms", "real", "raw", "iob", "private")
MANIFEST = "ARGUS_MOVE_PACK.json"
MAX_MB = 500


def allowed(rel: str) -> bool:
    """True if this repo-relative path may travel in a move pack."""
    p = PurePosixPath(rel.replace("\\", "/"))
    if p.is_absolute() or ".." in p.parts or not p.parts:
        return False
    low = str(p).lower()
    if p.suffix.lower() in BLOCKED_EXT or any(w in low for w in BLOCKED_WORDS):
        return False
    s = str(p)
    return any(s == k or (k.endswith("/") and s.startswith(k)) for k in KEEP)


def collect(repo: Path = REPO) -> tuple[list[str], list[str]]:
    """Files that will go in, and files in the kept folders that were left out (for the Hub to show)."""
    take, skipped = [], []
    for k in KEEP:
        base = repo / k
        files = [base] if not k.endswith("/") else (sorted(x for x in base.rglob("*") if x.is_file()) if base.is_dir() else [])
        for f in files:
            if not f.is_file():
                continue
            rel = f.relative_to(repo).as_posix()
            (take if allowed(rel) else skipped).append(rel)
    return take, skipped


def make(repo: Path = REPO, out_dir: Path = PACKS) -> tuple[Path | None, str]:
    take, skipped = collect(repo)
    if not take:
        return None, "Nothing to pack yet: no sign-offs, decisions or settings are saved on this laptop."
    size = sum((repo / r).stat().st_size for r in take)
    if size > MAX_MB * 2**20:
        return None, f"The records add up to {size / 2**20:.0f} MB, over the {MAX_MB} MB limit. Ask Claude to check what is in them."
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / f"ARGUS_move_pack_{datetime.now():%Y%m%d_%H%M}.zip"
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for r in take:
            z.write(repo / r, r)
        z.writestr(MANIFEST, json.dumps({"made": datetime.now().isoformat(timespec="seconds"), "files": take,
                                         "left_out": skipped, "rule": "records only, no spreadsheets or real data"}, indent=2))
    note = f" {len(skipped)} file(s) were left out by the data rules." if skipped else ""
    return path, f"Packed {len(take)} file(s), {size / 2**20:.1f} MB.{note}"


def check(data: bytes) -> tuple[list[str], list[str]]:
    """Entries of a move pack that may be restored, and entries that will be refused."""
    good, bad = [], []
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        if MANIFEST not in z.namelist():
            raise ValueError("This is not an ARGUS move pack.")
        for info in z.infolist():
            if info.is_dir() or info.filename == MANIFEST:
                continue
            (good if allowed(info.filename) else bad).append(info.filename)
    return good, bad


def restore(data: bytes, repo: Path = REPO, backups: Path = BACKUPS) -> str:
    good, bad = check(data)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    replaced = restored = 0
    root = repo.resolve()
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        for name in good:
            dest = (repo / name).resolve()
            if root not in dest.parents:          # belt and braces: never write outside the project folder
                bad.append(name)
                continue
            if dest.exists():
                bk = backups / stamp / name
                bk.parent.mkdir(parents=True, exist_ok=True)
                bk.write_bytes(dest.read_bytes())
                replaced += 1
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(z.read(name))
            restored += 1
    msg = f"Restored {restored} file(s)."
    if replaced:
        msg += f" {replaced} existing file(s) were kept in argus/hub/local/restore_backups/{stamp}/ first."
    if bad:
        msg += f" Refused {len(bad)} entr{'y' if len(bad) == 1 else 'ies'} that break the data rules."
    return msg
