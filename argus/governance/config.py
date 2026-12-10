"""ARGUS governance settings. One place, so the numbers are never scattered.

These are DOMAIN CALLS. The values below are the recommended defaults from the
Phase 5 design spec (calls 3 and 8). Change them here and nowhere else.
Synthetic data only.
"""

# ---- Call 3: DQ gate -------------------------------------------------------
# BLOCK = approval refused (the batch can only be rejected).
# WARN  = approval allowed only with --reason text, which is stored on the chain.
# Why components and not just the composite: the composite is a plain average of
# three numbers, so a bad component can hide. Worked example:
#   duplicate-only reload      (100 + 100 + 0)  / 3 = 66.67   (harmless resend)
#   a third of fields blank    (67  + 100 + 100)/ 3 = 89.00   (genuinely broken)
# The broken batch would outscore the harmless one under a composite-only gate.
DQ_BLOCK_MIN_NEW_ROWS = 1          # a batch that added zero rows has nothing to approve
DQ_BLOCK_MIN_COMPLETENESS = 95.0   # % of required fields non-blank
DQ_BLOCK_MIN_REFERENTIAL = 100.0   # % of hops whose references all resolve
DQ_BLOCK_MIN_COMPOSITE = 70.0
DQ_WARN_MIN_COMPOSITE = 90.0
DQ_WARN_ANY_DUPLICATES = True      # duplicates are normal in a resend: warn, not block

# ---- Call 8: self-approval in a solo project -------------------------------
# If True, one person may be both maker and checker, but it is LABELLED
# "self-approved (solo simulation)" on the chain, in the app and in reports.
ALLOW_SELF_APPROVAL = True
SELF_APPROVAL_LABEL = "self-approved (solo simulation)"
SELF_REJECTION_LABEL = "self-rejected (solo simulation)"
