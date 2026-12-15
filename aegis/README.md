# AEGIS: agentic AI governance for financial-crime models

Designed by Surojit S Pal; code written by Claude to his specification. Fictional data only.

Five agents, one fixed code supervisor, one human approval queue:

| Agent | Proposes | Signed by |
|---|---|---|
| inventory | AI register entry, mismatches, hidden-instruction findings | owner |
| classification | EU AI Act tier + RBI FREE-AI materiality, cited | owner + reviewer |
| model_card | model card + impact assessment, every figure grounded | owner + reviewer |
| monitoring | Six monitoring tests (T1-T6), one incident per failure | owner |
| change | baseline / re-validation request / change log | owner + reviewer (material) |

Built on `agentcore` (shared with THEMIS-Agent and ATLAS): hash-chained audit trail, approval queue that refuses agents and self-approval, tool allowlists, MCP 2026-07-28 server, Claude Agent SDK backend with structured outputs, no-model fallback, prompt-injection and invented-figure guards, evals with a release gate.

```
python -m pytest -q aegis/tests
python -m aegis.cli --home aegis_data --repo . run argus
python -m aegis.cli --home aegis_data --repo . queue
python -m aegis.cli --home aegis_data --repo . pack argus
```
