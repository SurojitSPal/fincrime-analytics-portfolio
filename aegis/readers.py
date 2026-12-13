"""Read Argus's own files without running its code: validation tables,
settings and the model's signal and exclusion lists (via ast, not import)."""
from __future__ import annotations

import ast
import csv
import os
import re


def read_settings(path: str) -> dict:
    out = {}
    with open(path, encoding="utf-8") as fh:
        for row in csv.DictReader(fh):
            v = row["value"]
            try:
                v = float(v) if "." in v else int(v)
            except ValueError:
                pass
            out[row["setting"]] = {"value": v, "meaning": row.get("meaning", "")}
    return out


def _split_row(line: str) -> list[str]:
    return [c.strip() for c in line.strip().strip("|").split("|")]


def read_validation_report(path: str) -> dict:
    """Sections -> markdown tables as lists of dicts. Also pulls the run line."""
    text = open(path, encoding="utf-8").read()
    sections, current, rows, header = {}, "intro", [], None
    run = re.search(r"Run (\d{4}-\d{2}-\d{2}) on (\w+) data", text)

    def flush():
        nonlocal rows, header
        if header and rows:
            sections.setdefault(current, []).append(rows)
        rows, header = [], None

    for line in text.splitlines():
        if line.startswith("#"):
            flush()
            current = line.lstrip("#").strip()
        elif line.strip().startswith("|"):
            cells = _split_row(line)
            if header is None:
                header = cells
            elif set("".join(cells)) <= set(":- "):
                continue
            else:
                rows.append(dict(zip(header, cells)))
        else:
            flush()
    flush()
    tests = []
    for name, tables in sections.items():
        for table in tables:
            for r in table:
                if "Mules caught (pass 85%)" in r or any(k.startswith("Mules caught") for k in r):
                    caught_key = next(k for k in r if k.startswith("Mules caught"))
                    ff_key = next(k for k in r if k.startswith("False flags"))
                    al_key = next(k for k in r if k.startswith("Alerts real"))
                    tests.append({"section": name, "version": r.get("Version"),
                                  "recall_pct": _pct(r[caught_key]), "recall_result": _res(r[caught_key]),
                                  "false_flag_pct": _pct(r[ff_key]), "false_flag_result": _res(r[ff_key]),
                                  "precision_pct": _pct(r[al_key]), "precision_result": _res(r[al_key]),
                                  "system_recall_pct": _pct(r.get("Rule + model: caught", "")),
                                  "system_false_flag_pct": _pct(r.get("Rule + model: false flags", ""))})
    weights = []
    for name, tables in sections.items():
        for table in tables:
            for r in table:
                if "signal" in r and "weight" in r:
                    weights.append({"signal": r["signal"], "weight": float(r["weight"]), "direction": r["direction"],
                                    "meaning": r.get("meaning", "")})
    return {"run_date": run.group(1) if run else None, "data_kind": run.group(2) if run else None,
            "tests": tests, "weights": weights, "sections": list(sections)}


def _pct(cell: str):
    m = re.search(r"(-?\d+(?:\.\d+)?)%", cell or "")
    return float(m.group(1)) if m else None


def _res(cell: str):
    m = re.search(r"\b(PASS|FAIL)\b", cell or "")
    return m.group(1) if m else None


def read_model_spec(path: str) -> dict:
    tree = ast.parse(open(path, encoding="utf-8").read())
    vals = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
            name = node.targets[0].id
            if name in ("FEATURES", "FEATURES_V2", "EXCLUDED", "MODEL_KIND") and name not in vals:
                try:
                    vals[name] = ast.literal_eval(node.value)
                except ValueError:
                    pass
    feats = list(vals.get("FEATURES", [])) + list(vals.get("FEATURES_V2", []))
    return {"model_kind": vals.get("MODEL_KIND"), "file": os.path.basename(path),
            "signals": [{"name": f[0], "transform": f[1], "meaning": f[2]} for f in feats],
            "excluded": [{"item": e[0], "reason": e[1]} for e in vals.get("EXCLUDED", [])]}
