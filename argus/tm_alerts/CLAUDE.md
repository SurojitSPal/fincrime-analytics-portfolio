# TM alerts (demo): instructions for Claude Code

This folder is a demo on a fictional bank. You have one job here, and only when asked:

**"Write the MIS summary"**
1. Read `reports/mis_facts_for_ai.json`. It holds counts and totals only; accounts are masked as Account A, B, C.
2. Write `reports/mis_ai_summary.md`: 5 to 8 short plain-English sentences for a head of transaction monitoring:
   what happened in the period, the worst scenario burst and what it may mean, the accounts to look at first,
   the high-value picture, open alerts past three days, and one suggested next step.
3. Use only numbers that are in the facts file. Do not invent figures, names, banks or account numbers.
   Say "fictional demo data" once.

Do not change any other file, run the engine, change alert statuses, or send anything anywhere.
The analyst then presses "Make the MIS report" in the app, which adds your summary marked as AI-written.
