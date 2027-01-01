"""Builds sample_data/ARGUS_demo_09_messy.csv from a clean synthetic sheet, with errors planted on purpose,
and sample_data/planted_errors.csv, the answer key the tests use. Synthetic data only.

    python make_messy_demo.py path\\to\\ARGUS_demo_04_mixed_month.csv
"""
from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd

HERE = Path(__file__).resolve().parent
OUT = HERE / "sample_data"
ACC, AMT, TXN, CMP = "Account Number", "Transaction Amount", "Transaction Date", "Complaint Date"


def build(source: Path):
    df = pd.read_csv(source, dtype=str, keep_default_na=False)
    df["Source file"] = "demo_09_messy.csv"
    key: list = []

    def plant(row, column, value, rule, what):
        df.at[row, column] = value
        key.append({"data_row": row + 1, "column": column, "rule_id": rule, "planted": what})

    plain = [i for i in df.index if df.at[i, "Layers"] == "1" and df.at[i, "Money transfer TO Account"] == ""
             and "," not in df.at[i, AMT] and i > 20]
    pick = iter(plain)

    # errors the source sheet already carries go into the answer key too
    for i in df.index:
        if df.at[i, "District"] == "":
            key.append({"data_row": i + 1, "column": "District", "rule_id": "DQ06", "planted": "in the source sheet: district blank"})
        if not df.at[i, "Layers"].strip().isdigit():
            key.append({"data_row": i + 1, "column": "Layers", "rule_id": "DQ11", "planted": "in the source sheet: layer as text"})
        if pd.isna(pd.to_datetime(df.at[i, CMP], format="%d-%m-%Y", errors="coerce")):
            key.append({"data_row": i + 1, "column": CMP, "rule_id": "DQ10", "planted": "in the source sheet: impossible date"})
        if df.at[i, "State"] and df.at[i, "State"].islower():
            key.append({"data_row": i + 1, "column": "State", "rule_id": "DQ12", "planted": "in the source sheet: state in lower case"})
    for i in df.index[df.duplicated()]:
        key.append({"data_row": i + 1, "column": "(whole row)", "rule_id": "DQ07", "planted": "in the source sheet: row repeated"})
    skip = {k["data_row"] - 1 for k in key}
    plain = [i for i in plain if i not in skip]
    pick = iter(plain)

    for _ in range(4):
        plant(next(pick), ACC, "", "DQ02", "receiving account left blank")
    for _ in range(3):
        plant(next(pick), "State", "", "DQ05", "state left blank")
    for _ in range(3):
        i = next(pick)
        plant(i, AMT, "-" + df.at[i, AMT], "DQ09", "negative amount")
    for text in ("five thousand", "N.A.?"):
        plant(next(pick), AMT, text, "DQ09", "amount typed as words")
    for _ in range(3):
        i = next(pick)
        plant(i, CMP, "31-11-2026", "DQ10", "date that does not exist")
    for bad in ("Layer 1", "L1", "Layer1"):
        plant(next(pick), "Layers", bad, "DQ11", "layer written as text")
    for bad in ("Tamilnadu", "Orissa", "maharashtra", "DELHI"):
        plant(next(pick), "State", bad, "DQ12", "state spelt another way")
    for bad in ("SYNB123", "SYNB-0525554", "0525554SYNB"):
        plant(next(pick), "IFSC Code", bad, "DQ13", "broken IFSC code")
    for bad in ("upi", "Imps ", "U P I", "wallet", "imps"):
        plant(next(pick), "Mode of Payment", bad, "DQ15", "payment mode written another way")
    for _ in range(3):
        i = next(j for j in pick if df.at[j, "Disputed Amount"] != "")
        plant(i, "Disputed Amount", f"{float(df.at[i, AMT]) * 3:.2f}", "DQ16", "disputed above the amount")
    for _ in range(3):
        i = next(pick)
        plant(i, TXN, "25-12-2026 10:00:00", "DQ17", "transaction dated after the complaint")
    for _ in range(3):
        i = next(pick)
        plant(i, TXN, "01-07-2026 10:00:00", "DQ19", "reported more than 30 days later")
    for _ in range(2):
        plant(next(pick), AMT, "980000000.00", "DQ20", "amount far above the rest (extra zeros)")

    # one mule account written three ways: the score sees three accounts
    top = df.loc[df[ACC] != "", ACC].value_counts().index[0]
    rows = [i for i in df.index if df.at[i, ACC] == top]
    third = max(len(rows) // 3, 1)
    for i in rows[:third]:
        plant(i, ACC, "000" + top, "DQ14", "same account with leading zeros")
    for i in rows[third:2 * third]:
        plant(i, ACC, top[:4] + " " + top[4:], "DQ14", "same account with a space")

    # a second account split by a space only: each half is under the hub line, together they are a hub
    second = "99994000000014"
    rows2 = [i for i in df.index if df.at[i, ACC] == second]
    for i in rows2[:len(rows2) // 2]:
        plant(i, ACC, second[:5] + " " + second[5:], "DQ14", "small account split in two by a space")

    # broken money trail: a layer 2 row whose account no layer 1 row sent money to
    for i in [j for j in df.index if df.at[j, "Layers"] == "2" and df.at[j, "Money transfer TO Account"] == ""][:3]:
        plant(i, ACC, f"9999400099{i:04d}", "DQ18", "layer 2 account nobody sent money to")
        plant(i, "Transaction Id / UTR Number", f"99400099{i:04d}", "DQ18", "and a transaction ID nobody sent")

    # one transaction ID on two different transfers
    a, b = next(pick), next(pick)
    plant(b, "Transaction Id / UTR Number", df.at[a, "Transaction Id / UTR Number"], "DQ08", "transaction ID reused")
    key.append({"data_row": a + 1, "column": "Transaction Id / UTR Number", "rule_id": "DQ08", "planted": "the first use of that ID"})

    # exact repeats, added at the end
    dups = [next(pick) for _ in range(5)]
    base = len(df)
    df = pd.concat([df, df.loc[dups]], ignore_index=True)
    for n in range(len(dups)):
        key.append({"data_row": base + n + 1, "column": "(whole row)", "rule_id": "DQ07", "planted": "row repeated exactly"})

    OUT.mkdir(exist_ok=True)
    df.to_csv(OUT / "ARGUS_demo_09_messy.csv", index=False)
    pd.DataFrame(key).to_csv(OUT / "planted_errors.csv", index=False)
    print(f"{len(df)} rows, {len(key)} planted errors")


if __name__ == "__main__":
    default = HERE.parent / "mulehunter_parallel" / "sample_data" / "ARGUS_demo_04_mixed_month.csv"
    build(Path(sys.argv[1]) if len(sys.argv) > 1 else default)
