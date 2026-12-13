"""SQL for each logic template. One query per template, parameterised from
the scenario's row, so a threshold change is a data change, never a code change.

Every query reads the temp table eng_t (the run's transactions for in-scope
accounts, built by rule_engine.py) and returns one row per account:
    account_id, measure, at_ts
measure = the largest value of the scenario's primary parameter (an amount,
or a count for band-hugging) seen in any window where every other condition
holds; at_ts = the transaction that ends that window. This is the same
definition as checks/reference_measures.py, and the two must agree.

Sliding windows of N days use RANGE ... (N days - 1 microsecond) PRECEDING,
so a transaction exactly N days earlier falls outside, as in the reference.

Evaluation period: eng_t runs from the start of the data to the end of the
period, so every window and dormancy gap has its history; a window counts only
if its anchor (window end, reactivation, month, account opening) falls on or
after %(eval_from)s. For the full year or the tuning months eval_from is the
data start, so nothing is cut.
"""

STRICT = "(%(window_days)s * interval '1 day' - interval '1 microsecond')"

CUM_SUB_CEILING = f"""
WITH f AS (
    SELECT account_id, ts, txn_id, amount FROM eng_t
    WHERE (%(channel_filter)s = 'any' OR channel = %(channel_filter)s)
      AND direction = %(direction_filter)s
      AND amount >= %(per_txn_floor)s AND amount < %(per_txn_ceiling)s),
w AS (
    SELECT account_id, ts, txn_id,
           sum(amount) OVER win AS s, count(*) OVER win AS n
    FROM f WINDOW win AS (PARTITION BY account_id ORDER BY ts RANGE BETWEEN {STRICT} PRECEDING AND CURRENT ROW))
SELECT DISTINCT ON (account_id) account_id, s AS measure, ts AS at_ts
FROM w WHERE n >= %(min_count)s AND ts >= %(eval_from)s
ORDER BY account_id, s DESC, ts
"""

PASS_THROUGH = """
WITH c AS (SELECT account_id, ts, amount FROM eng_t WHERE direction = 'C'),
x AS (
    SELECT c.account_id, c.ts, c.amount,
           (SELECT coalesce(sum(d.amount), 0) FROM eng_t d
             WHERE d.account_id = c.account_id AND d.direction = 'D'
               AND d.ts > c.ts AND d.ts <= c.ts + %(window_hours)s * interval '1 hour') AS dsum
    FROM c)
SELECT DISTINCT ON (account_id) account_id, amount AS measure, ts AS at_ts
FROM x WHERE dsum >= %(ratio_pct)s / 100.0 * amount AND ts >= %(eval_from)s
ORDER BY account_id, amount DESC, ts
"""

# Fan-in windows count DISTINCT senders, which a window function can't do, so
# each credit looks back over earlier credits (eng_c is indexed for this).
FAN_IN = """
WITH x AS (
    SELECT c.account_id, c.ts, w.total, w.ncp, w.t_lo
    FROM eng_c c, LATERAL (
        SELECT sum(c2.amount) AS total, count(DISTINCT c2.counterparty_id) AS ncp, min(c2.ts) AS t_lo
        FROM eng_c c2
        WHERE c2.account_id = c.account_id AND c2.rn <= c.rn
          AND c2.ts > c.ts - %(window_days)s * interval '1 day') w)
SELECT DISTINCT ON (account_id) account_id, total AS measure, ts AS at_ts
FROM x WHERE ncp >= %(min_counterparties)s AND ts >= %(eval_from)s
ORDER BY account_id, total DESC, ts
"""

FAN_IN_CASHOUT = """
WITH x AS (
    SELECT c.account_id, c.ts, w.total, w.ncp, w.t_lo
    FROM eng_c c, LATERAL (
        SELECT sum(c2.amount) AS total, count(DISTINCT c2.counterparty_id) AS ncp, min(c2.ts) AS t_lo
        FROM eng_c c2
        WHERE c2.account_id = c.account_id AND c2.rn <= c.rn
          AND c2.ts > c.ts - %(window_days)s * interval '1 day') w
    WHERE w.ncp >= %(min_counterparties)s),
y AS (
    SELECT x.*, (SELECT coalesce(sum(d.amount), 0) FROM eng_t d
                  WHERE d.account_id = x.account_id AND d.direction = 'D' AND d.channel IN ('atm', 'cash')
                    AND d.ts >= x.t_lo AND d.ts <= x.ts + %(window_days)s * interval '1 day') AS cashout
    FROM x)
SELECT DISTINCT ON (account_id) account_id, total AS measure, ts AS at_ts
FROM y WHERE cashout >= %(ratio_pct)s / 100.0 * total AND ts >= %(eval_from)s
ORDER BY account_id, total DESC, ts
"""

_DORMANT = """
WITH g AS (
    SELECT account_id, ts, lag(ts) OVER (PARTITION BY account_id ORDER BY ts) AS prev FROM eng_t),
k AS (SELECT account_id, ts AS t0 FROM g
      WHERE prev IS NOT NULL AND ts - prev >= %(dormancy_days)s * interval '1 day'),
x AS (
    SELECT k.account_id, k.t0, s.cr, s.db
    FROM k, LATERAL (
        SELECT coalesce(sum(amount) FILTER (WHERE direction = 'C'), 0) AS cr,
               coalesce(sum(amount) FILTER (WHERE direction = 'D'), 0) AS db
        FROM eng_t d WHERE d.account_id = k.account_id
          AND d.ts >= k.t0 AND d.ts < k.t0 + %(window_days)s * interval '1 day') s)
SELECT DISTINCT ON (account_id) account_id, cr AS measure, t0 AS at_ts
FROM x WHERE {cond} AND t0 >= %(eval_from)s
ORDER BY account_id, cr DESC, t0
"""
DORMANT_REACTIVATION = _DORMANT.format(cond="TRUE")
DORMANT_PASS_OUT = _DORMANT.format(cond="db >= %(ratio_pct)s / 100.0 * cr")

BAND_HUGGING = f"""
WITH f AS (
    SELECT account_id, ts FROM eng_t
    WHERE (%(channel_filter)s = 'any' OR channel = %(channel_filter)s)
      AND direction = %(direction_filter)s
      AND amount >= %(ref_limit)s * %(band_low_pct)s / 100.0 AND amount < %(ref_limit)s),
w AS (
    SELECT account_id, ts, count(*) OVER (PARTITION BY account_id ORDER BY ts
           RANGE BETWEEN {STRICT} PRECEDING AND CURRENT ROW) AS n FROM f)
SELECT DISTINCT ON (account_id) account_id, n::numeric AS measure, ts AS at_ts
FROM w WHERE ts >= %(eval_from)s ORDER BY account_id, n DESC, ts
"""

PROFILE_DEVIATION = """
WITH mth AS (
    SELECT t.account_id, date_trunc('month', t.ts) AS mon, sum(t.amount) AS cr, max(t.ts) AS last_ts
    FROM eng_t t WHERE t.direction = 'C' GROUP BY 1, 2)
SELECT DISTINCT ON (m.account_id) m.account_id, m.cr AS measure, m.last_ts AS at_ts
FROM mth m JOIN accounts a USING (account_id)
WHERE m.cr >= %(ratio_pct)s / 100.0 * a.declared_monthly_turnover AND m.mon >= date_trunc('month', %(eval_from)s::timestamp)
ORDER BY m.account_id, m.cr DESC, m.last_ts
"""

NEW_ACCOUNT_INFLOW = """
SELECT t.account_id, sum(t.amount) AS measure, max(t.ts) AS at_ts
FROM eng_t t JOIN accounts a USING (account_id)
WHERE a.open_date >= %(data_start)s AND a.open_date >= %(eval_from)s::date AND t.direction = 'C'
  AND t.ts >= a.open_date AND t.ts < a.open_date + %(window_days)s * interval '1 day'
GROUP BY t.account_id
"""

TEMPLATES = {k: v for k, v in globals().items() if k.isupper() and not k.startswith("_") and k != "STRICT"}
