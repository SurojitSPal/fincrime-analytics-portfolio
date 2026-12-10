"""ARGUS data-quality gate: decides whether a batch may be approved.

Pure function, no database access, so the review command and the Streamlit page
show exactly the same verdict. Thresholds live in config.py (domain calls).

Verdicts
--------
BLOCK  approval refused. The batch can only be rejected.
WARN   approval allowed only with a stated reason (stored on the audit chain).
PASS   nothing to flag.

Batches loaded before Phase 5 have no stored DQ components (only the composite),
so those can only be checked on row count and composite; that fact is itself
reported as a warning rather than guessed around.
"""

from governance import config


def _num(value):
    return None if value is None else float(value)


def evaluate(batch):
    """batch: mapping with row_count, dq_score, dq_completeness_pct,
    dq_referential_pct, dq_duplicate_pct (any of the last four may be None)."""
    blocks, warns = [], []

    rows = batch.get("row_count")
    attached = batch.get("attached_rows")   # rows physically attached to this batch (None = unknown)
    composite = _num(batch.get("dq_score"))
    completeness = _num(batch.get("dq_completeness_pct"))
    referential = _num(batch.get("dq_referential_pct"))
    duplicate = _num(batch.get("dq_duplicate_pct"))

    effective_rows = max(rows or 0, attached or 0)
    if effective_rows < config.DQ_BLOCK_MIN_NEW_ROWS:
        blocks.append("batch added no new rows (nothing to approve; reject it)")
    elif (rows or 0) < config.DQ_BLOCK_MIN_NEW_ROWS and attached:
        warns.append(f"recorded row_count is {rows or 0} but {attached} rows are attached to this batch "
                     "(early loader did not record it); treat the attached count as the truth")
    if composite is None:
        warns.append("no dq_score recorded (batch pre-dates DQ scoring); quality was not measured at load time")
    elif composite < config.DQ_BLOCK_MIN_COMPOSITE:
        blocks.append(f"composite DQ {composite:.2f} is below {config.DQ_BLOCK_MIN_COMPOSITE:.0f}")
    elif composite < config.DQ_WARN_MIN_COMPOSITE:
        warns.append(f"composite DQ {composite:.2f} is below {config.DQ_WARN_MIN_COMPOSITE:.0f}")

    if completeness is None or referential is None or duplicate is None:
        warns.append("DQ components not recorded (pre-Phase-5 batch); only the composite was checked")
    else:
        if completeness < config.DQ_BLOCK_MIN_COMPLETENESS:
            blocks.append(f"completeness {completeness:.2f}% is below {config.DQ_BLOCK_MIN_COMPLETENESS:.0f}%")
        if referential < config.DQ_BLOCK_MIN_REFERENTIAL:
            blocks.append(f"referential integrity {referential:.2f}% is below {config.DQ_BLOCK_MIN_REFERENTIAL:.0f}%")
        if config.DQ_WARN_ANY_DUPLICATES and duplicate > 0:
            warns.append(f"duplicate rate {duplicate:.2f}% (rows already loaded earlier were skipped)")

    verdict = "BLOCK" if blocks else ("WARN" if warns else "PASS")
    return {"verdict": verdict, "blocks": blocks, "warns": warns}
