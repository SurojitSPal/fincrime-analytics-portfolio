"""agentcore: the shared agent layer for AEGIS, THEMIS-Agent and ATLAS.

Design rules (the same for every project that uses this layer):
  1. An agent proposes; a named human decides. Nothing an agent makes is final
     until it passes the approval queue (maker-checker).
  2. Numbers come from tools (code), never from a language model's own text.
  3. Every agent step, tool call, prompt version and model version is written
     to a hash-chained audit trail, so any decision can be replayed and any
     later edit is detected.
  4. Data is data: file contents, complaint text and documents are wrapped as
     untrusted and scanned for hidden instructions; they never steer control flow.
  5. Each agent may call only the tools on its allowlist, inside step, tool-call
     and spend limits.
  6. A "no-model" backend makes every agent run without a language model, so
     demos and tests always work and results are repeatable.

Synthetic data only. Designed by Surojit S Pal; code written by Claude to his
specification.
"""
__version__ = "0.1.0"
