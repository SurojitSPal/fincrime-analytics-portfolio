"""Loading a file and the helpers every sub-tab shares.

The dashboard's engine (argus/dashboard/engine.py) is imported read-only, so this pane reads columns, dates and
accounts exactly the way the dashboard does, and scores with the dashboard's own formula. Nothing here changes it.
No Streamlit in this file, so it can be tested on its own.
"""
from __future__ import annotations

import csv
import hashlib
import io
import os
import sys
from dataclasses import dataclass
from pathlib import Path

import pandas as pd
from openpyxl.utils import get_column_letter

HERE = Path(__file__).resolve().parent
CONFIG = HERE / "config"
SAMPLE = HERE / "sample_data"
STATE = Path(os.environ.get("ARGUS_DM_STATE") or HERE / "state")
sys.path.append(str(HERE.parent / "dashboard"))

import engine as E  # noqa: E402  the ARGUS dashboard engine, used read-only

BLANK = {"", "nan", "none", "null", "-", "na", "n/a", "nat"}
EXTRA = {"ifsc": ("IFSC code", ("ifsccode", "ifsc")), "card": ("Card number", ("cardnumber", "cardno"))}
ACCOUNT_FIELDS = ("to_account", "from_account", "onward_account")
MASKED_FIELDS = ACCOUNT_FIELDS + ("card", "utr", "onward_utr", "complaint_id")


@dataclass
class Loaded:
    name: str
    sha: str
    df: pd.DataFrame      # the file's rows exactly as read: never edited
    mapping: dict         # field -> column name (only fields found)
    sheet: str = ""       # sheet the rows came from ("" for a CSV file)
    row_numbers: tuple = ()   # for each data row, its row number as Excel shows it
    header_number: int = 1
    positions: tuple = ()     # each row's place in the table with its header, blank rows included
    full_rows: int = 0
    orig: tuple = ()          # in a changed copy: each row's place in the loaded file
    version: str = ""        # the approved requests applied to this copy

    def col(self, field: str) -> pd.Series:
        c = self.mapping.get(field)
        if c is None:
            return pd.Series([None] * len(self.df), index=self.df.index, dtype=object)
        return self.df[c]

    def has(self, field: str) -> bool:
        return self.mapping.get(field) is not None

    def row_no(self, i: int) -> int:
        """Row number of data row i in the file, as Excel shows it."""
        return int(self.row_numbers[i]) if self.row_numbers else int(i) + 2

    def letter(self, column: str) -> str:
        """Excel column letter of a column."""
        return get_column_letter(list(self.df.columns).index(column) + 1)

    def label(self, field: str) -> str:
        return self.mapping.get(field) or field


def is_blank(x) -> bool:
    if x is None:
        return True
    if not isinstance(x, str) and pd.isna(x):
        return True
    return str(x).strip().lower() in BLANK


def blank_mask(s: pd.Series) -> pd.Series:
    return s.map(is_blank).astype(bool)


def text(x) -> str:
    """A cell as text. 123.0 read from Excel is shown as 123."""
    if is_blank(x):
        return ""
    if isinstance(x, float) and x.is_integer():
        x = int(x)
    return str(x)


def mask(x) -> str:
    """Last four characters only, for account, card and reference numbers on screen."""
    s = text(x).strip()
    return s if len(s) <= 4 else "•••• " + s[-4:]


def map_columns(columns) -> dict:
    found = {f: c for f, c in E.guess_mapping(columns).items() if c is not None}
    used = set(found.values())
    for field, (_, names) in EXTRA.items():
        hit = next((c for c in columns if c not in used and E.norm(c) in names), None)
        if hit is not None:
            found[field] = hit
            used.add(hit)
    return found


def record_numbers(data: bytes) -> list:
    """For a CSV file: the row number Excel shows for each row the reader keeps (it drops empty lines)."""
    for enc in ("utf-8-sig", "latin-1"):
        try:
            body = data.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    csv.field_size_limit(10_000_000)
    return [n for n, rec in enumerate(csv.reader(io.StringIO(body, newline="")), 1)
            if not (len(rec) == 0 or (len(rec) == 1 and not rec[0].strip()))]


def load(name: str, data: bytes, sheet: str | None = None, header_row: int | None = None, mapping: dict | None = None) -> Loaded:
    """Read a file the way the dashboard does. sheet, header_row (0-based) and mapping may be the dashboard's own
    choices; left empty they are detected."""
    tables = E.read_tables(name, data)
    if sheet is None or sheet not in tables:
        sheet, _ = E.auto_sheets(tables)
    raw = tables[sheet]
    if header_row is None:
        header_row = E.detect_header_row(raw)
    df = E.with_header(raw, int(header_row))
    full = len(df)
    keep = [i for i, row in enumerate(df.itertuples(index=False, name=None)) if not all(is_blank(v) for v in row)]
    df = df.iloc[keep].reset_index(drop=True)
    is_csv = name.lower().endswith((".csv", ".txt"))
    numbers = record_numbers(data) if is_csv else None
    position = lambda r: numbers[r] if numbers and r < len(numbers) else r + 1
    found = map_columns(df.columns)
    if mapping is not None:     # the dashboard's matching wins; IFSC and card are still found by name
        found = {f: c for f, c in mapping.items() if c is not None and c in df.columns}
        found.update({f: c for f, c in map_columns(df.columns).items() if f in EXTRA and c not in found.values()})
    return Loaded(name=name, sha=hashlib.sha256(data).hexdigest(), df=df, mapping=found,
                  sheet="" if is_csv else sheet, row_numbers=tuple(position(int(header_row) + 1 + i) for i in keep),
                  header_number=position(int(header_row)), positions=tuple(keep), full_rows=full)


def detection(df: pd.DataFrame, mapping: dict):
    """Run the dashboard's own scoring on a copy of these rows. Returns (scores table, set of hub account IDs),
    or (None, reason) when the file cannot be scored."""
    m = {f: c for f, c in mapping.items() if f in E.FIELDS}
    try:
        ds = E.prepare(df.copy(), m)
        scores, _ = E.apply_hub_rule(E.score_accounts(ds.hops, ds.ncrp))
    except Exception as exc:  # missing required columns or unreadable layout
        return None, str(exc)
    return scores, set(scores.loc[scores["is_hub"], "account_id"])
