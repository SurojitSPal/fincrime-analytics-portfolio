"""Period report: how each scenario performs, quarter by quarter, under a rulebook
version from the change register, next to the baseline (v1).

The report recomputes every figure from the engine; it carries no agent text.
Synthetic data only.
"""
from __future__ import annotations

import pandas as pd

from . import metrics as M
from .data import ThemisData


def quarters(periods: pd.DataFrame) -> list[tuple[str, str, str]]:
    q = periods[periods["period_type"] == "quarter"]
    if q.empty:   # fall back to months
        q = periods[periods["period_type"] == "month"]
    out = []
    for _, r in q.iterrows():
        end = (pd.Timestamp(r["period_end"]) + pd.Timedelta(days=1)).strftime("%Y-%m-%d")
        out.append((r["period_key"], pd.Timestamp(r["period_start"]).strftime("%Y-%m-%d"), end))
    return out


def table(data_dir, rulebook: pd.DataFrame, periods: list[tuple[str, str, str]], label: str) -> pd.DataFrame:
    d = ThemisData(data_dir, rulebook=rulebook)
    rows = []
    for key, a, b in periods:
        m = d.measures(span=(a, b))
        for sid, g in m.groupby("scenario_id"):
            s = M.score(g, d.labels, sid, period=(a, b))
            rows.append(dict(rulebook=label, period=key, **{k: s[k] for k in (
                "scenario_id", "alerts", "true_positive_alerts", "planted_aimed", "planted_captured", "planted_btl",
                "yield_pct", "capture_pct", "btl_pct", "tier")}))
    return pd.DataFrame(rows)


def build(data_dir, register, version: int | None = None) -> tuple[pd.DataFrame, str]:
    d0 = ThemisData(data_dir)
    per = quarters(d0.periods_table)
    v = version or register.current_version()
    base = table(data_dir, register.rulebook(1), per, "v1")
    df = base if v == 1 else pd.concat([base, table(data_dir, register.rulebook(v), per, f"v{v}")], ignore_index=True)
    L = [f"# THEMIS period report (synthetic data)", "",
         f"Rulebook v{v} against the baseline v1, by quarter. Figures are recomputed by the rule engine; "
         "planted cases count in the quarter their pattern starts. Tiers follow the signed-off rule "
         "(Green: yield 20%+, capture 70%+, BTL 20% or less; Red: yield under 5%, capture under 40% or BTL over 40%).", ""]
    for key, _, _ in per:
        L += [f"## {key}", "", "| Scenario | v1 alerts | v1 tier |" + (f" v{v} alerts | v{v} tier |" if v != 1 else ""),
              "|---|---|---|" + ("---|---|" if v != 1 else "")]
        b = df[(df["period"] == key) & (df["rulebook"] == "v1")].set_index("scenario_id")
        c = df[(df["period"] == key) & (df["rulebook"] == f"v{v}")].set_index("scenario_id")
        for sid in b.index:
            line = f"| {sid} | {b.loc[sid, 'alerts']} | {b.loc[sid, 'tier']} |"
            if v != 1:
                line += f" {c.loc[sid, 'alerts']} | {c.loc[sid, 'tier']} |"
            L.append(line)
        L.append("")
    return df, "\n".join(L)


def main():
    import argparse
    from pathlib import Path

    from .run_themis import ROOT, open_stores
    ap = argparse.ArgumentParser(description="THEMIS period report: a rulebook version against v1, by quarter.")
    ap.add_argument("--data", default=str(ROOT / "data" / "synthetic"))
    ap.add_argument("--out", default=str(ROOT / "reports" / "themis"))
    ap.add_argument("--version", type=int, default=None, help="rulebook version (default: the one in force)")
    a = ap.parse_args()
    _, _, register = open_stores(Path(a.out))
    df, md = build(Path(a.data), register, a.version)
    df.to_csv(Path(a.out) / "period_report.csv", index=False)
    (Path(a.out) / "PERIOD_REPORT.md").write_text(md)
    print(f"Report: {Path(a.out) / 'PERIOD_REPORT.md'}")


if __name__ == "__main__":
    main()
