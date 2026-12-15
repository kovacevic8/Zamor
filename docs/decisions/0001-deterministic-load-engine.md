# ADR 0001 — Deterministic load engine separate from the LLM
Status: accepted

The LLM converts language to structure; a pure-Python engine computes every number from that
structure and a versioned knowledge base. Reasons: testability, auditability ("how was this
calculated?"), reproducibility (same input + KB version = same output), cost, and avoiding
fabricated numbers. Consequence: the parser schema is the only interface between them.

**Amended by ADR 0003 (2026-12-03).** For activities the knowledge base does not know, an AI
estimator may supply anchored involvement levels through a second interface. The engine still
computes every stored number, and a raw model number is never stored as an estimate. See
`0003-ai-load-estimator.md`.
