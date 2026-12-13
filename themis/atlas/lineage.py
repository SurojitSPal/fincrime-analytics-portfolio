"""ATLAS lineage: which monitoring scenarios read which data element.

The map is built from the rulebook itself (each scenario's logic template,
channel filter and segment scope), so it can't drift from the rules: change a
scenario and its lineage changes with it. Three elements feed every scenario
whatever the template says: the transaction key (duplicates double-count),
the ingest time (a late row misses the daily run) and the daily row count.

Path for every element:
    Core banking (synthetic source) -> daily TM feed -> THEMIS rule engine
    (staging) -> scenario
"""
from __future__ import annotations

import pandas as pd

TEMPLATE_FIELDS = {
    "CUM_SUB_CEILING": ["transactions.amount", "transactions.direction", "transactions.ts"],
    "PASS_THROUGH": ["transactions.amount", "transactions.direction", "transactions.ts"],
    "FAN_IN": ["transactions.amount", "transactions.direction", "transactions.ts", "transactions.counterparty_id"],
    "FAN_IN_CASHOUT": ["transactions.amount", "transactions.direction", "transactions.ts",
                       "transactions.counterparty_id", "transactions.channel"],
    "DORMANT_REACTIVATION": ["transactions.amount", "transactions.direction", "transactions.ts"],
    "DORMANT_PASS_OUT": ["transactions.amount", "transactions.direction", "transactions.ts"],
    "BAND_HUGGING": ["transactions.amount", "transactions.direction", "transactions.ts"],
    "PROFILE_DEVIATION": ["transactions.amount", "transactions.direction", "transactions.ts",
                          "accounts.declared_monthly_turnover"],
    "NEW_ACCOUNT_INFLOW": ["transactions.amount", "transactions.direction", "transactions.ts",
                           "accounts.open_date", "accounts.segment"],
}
ALWAYS = ["transactions.txn_id", "transactions.account_id", "transactions.ingest_ts",
          "transactions.row_count", "accounts.account_id"]
PATH = ["Core banking (synthetic source)", "Daily TM feed", "THEMIS rule engine (staging)"]


def fields_for(sc) -> list[str]:
    f = list(ALWAYS) + TEMPLATE_FIELDS[sc.logic_template]
    if str(sc.channel_filter) != "any":
        f.append("transactions.channel")
    if str(sc.segment_scope) != "ALL":
        f.append("accounts.segment")
    return sorted(set(f))


def lineage_table(rulebook: pd.DataFrame) -> pd.DataFrame:
    """One row per (scenario, field): the edge list."""
    rows = []
    for sc in rulebook.itertuples(index=False):
        for f in fields_for(sc):
            table, field = f.split(".")
            rows.append(dict(scenario_id=sc.scenario_id, scenario_name=sc.scenario_name,
                             logic_template=sc.logic_template, table_name=table, field=field,
                             always=f in ALWAYS))
    return pd.DataFrame(rows)


def scenarios_for(lineage: pd.DataFrame, table: str, field: str) -> list[str]:
    hit = lineage[(lineage["table_name"] == table) & (lineage["field"] == field)]
    return sorted(hit["scenario_id"].unique())


def mermaid(lineage: pd.DataFrame, cde: pd.DataFrame) -> str:
    """A diagram of critical data elements to scenarios (GitHub renders mermaid)."""
    out = ["flowchart LR", '  SRC["Core banking (synthetic source)"] --> FEED["Daily TM feed"]']
    for c in cde.itertuples(index=False):
        out.append(f'  FEED --> {c.cde_id.replace("-", "")}["{c.cde_id} {c.table_name}.{c.field}"]')
        for s in scenarios_for(lineage, c.table_name, c.field):
            out.append(f'  {c.cde_id.replace("-", "")} --> {s.replace("-", "")}["{s}"]')
    return "\n".join(out) + "\n"
