"""A copy of the loaded file as an Excel workbook with every failing cell coloured, and a list that links to each one.

Rows and columns keep their numbers from the source file, so a cell such as N14 is the same N14 in both.
The workbook holds the file's real values: it is made only when asked and stays on this computer.
"""
from __future__ import annotations

import io

import pandas as pd
from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.hyperlink import Hyperlink

import approval as A
import core

RED = PatternFill("solid", fgColor="FF9A9A")
AMBER = PatternFill("solid", fgColor="FFD97A")
GREY = PatternFill("solid", fgColor="D9D9D9")
PURPLE = PatternFill("solid", fgColor="C9B3FF")
FILL = {"high": RED, "medium": AMBER, "low": GREY}
ILLEGAL = dict.fromkeys(c for c in range(32) if c not in (9, 10, 13))


def _put(ws, row, col, value):
    """Write a value as plain data: text that starts with = stays text, never a formula."""
    cell = ws.cell(row=row, column=col)
    if isinstance(value, str):
        cell.value = value.translate(ILLEGAL)
        cell.data_type = "s"
    elif value is None or pd.isna(value):
        cell.value = None
    else:
        cell.value = value.item() if hasattr(value, "item") else value
    return cell


def workbook(f: core.Loaded, loc: pd.DataFrame, controls: pd.DataFrame, original: core.Loaded | None = None,
             applied=()) -> bytes:
    """f is the approved copy. Removed rows stay in the sheet, struck through, so no row number moves."""
    shown = f
    if applied and original is not None:
        shown, _, _ = A.apply_changes(original, [c for c in applied if c["column"] != A.ROW])
    wb = Workbook()
    data = wb.active
    data.title = "Data"
    for j, name in enumerate(shown.df.columns, 1):
        _put(data, shown.header_number, j, str(name)).font = Font(bold=True)
        data.column_dimensions[get_column_letter(j)].width = min(max(len(str(name)) + 2, 12), 34)
    for i, row in enumerate(shown.df.itertuples(index=False, name=None)):
        for j, v in enumerate(row, 1):
            _put(data, shown.row_no(i), j, v)
    data.freeze_panes = data.cell(row=shown.header_number + 1, column=1)
    rank = {"high": 0, "medium": 1, "low": 2}
    worst: dict = {}
    for r in loc.to_dict("records"):
        cells = ([get_column_letter(j) + str(r["Row"]) for j in range(1, len(f.df.columns) + 1)]
                 if r["Column name"] == "(whole row)" else [r["Cell"]])
        for c in cells:
            if c not in worst or rank[r["Priority"]] < rank[worst[c]]:
                worst[c] = r["Priority"]
    for c, p in worst.items():
        data[c].fill = FILL[p]
    for c in applied:
        if c["column"] == A.ROW:
            for j in range(1, len(shown.df.columns) + 1):
                cell = data.cell(row=c["row"], column=j)
                cell.font, cell.fill = Font(strike=True), PURPLE
        else:
            cell = data[c["cell"]]
            cell.fill = PURPLE
            cell.comment = Comment(f"Modified. Was: {c['before'] or '(blank)'}. {c['request']}: proposed by "
                                   f"{c['made_by']}, approved by {c['decided_by']} on {c['decided_at'].replace('T', ' ')}.", "ARGUS")
    if applied:
        log = wb.create_sheet("Changes", 0)
        head = ["Request", "Cell", "Column name", "Old value", "New value", "Proposed by", "Proposed on",
                "Approved by", "Approved on", "Reason"]
        keys = ["request", "cell", "column", "before", "after", "made_by", "made_at", "decided_by", "decided_at", "reason"]
        log.append(head)
        for c in applied:
            n = log.max_row + 1
            for j, key in enumerate(keys, 1):
                _put(log, n, j, c[key].replace("T", " ") if key.endswith("_at") else c[key])
        for j, w in enumerate((10, 12, 28, 26, 26, 12, 20, 12, 20, 50), 1):
            log.column_dimensions[get_column_letter(j)].width = w
        for cell in log[1]:
            cell.font = Font(bold=True)

    fails = wb.create_sheet("Failures", 0)
    head = ["Control", "Control result", "Priority", "Cell (click to open)", "Row", "Column", "Column name", "Value", "What is wrong"]
    fails.append(head)
    for r in loc.to_dict("records"):
        n = fails.max_row + 1
        for j, key in enumerate(["Control", "Control result", "Priority", "Cell", "Row", "Column", "Column name", "Value", "What is wrong"], 1):
            _put(fails, n, j, r[key])
        link = fails.cell(row=n, column=4)
        link.hyperlink = Hyperlink(ref=link.coordinate, location=f"'Data'!{r['Cell']}")     # a jump inside the workbook
        link.style = "Hyperlink"
    wb.create_sheet("Controls", 1).append(list(controls.columns))
    for row in controls.itertuples(index=False, name=None):
        ws = wb["Controls"]
        n = ws.max_row + 1
        for j, v in enumerate(row, 1):
            _put(ws, n, j, v)
    for ws, widths in ((fails, [9, 18, 9, 20, 8, 10, 30, 30, 55]), (wb["Controls"], [9, 58, 15, 9, 9, 12, 13, 12, 12, 20, 11])):
        for j, w in enumerate(widths, 1):
            ws.column_dimensions[get_column_letter(j)].width = w
        for c in ws[1]:
            c.font = Font(bold=True)
            c.alignment = Alignment(wrap_text=True, vertical="top")
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions
    buf = io.BytesIO()
    wb.save(buf)
    return buf.getvalue()
