# ADR 0001 — Deterministic load engine separate from the LLM
Status: accepted

The LLM converts language to structure; a pure-Python engine computes every number from that
structure and a versioned knowledge base. Reasons: testability, auditability ("how was this
calculated?"), reproducibility (same input + KB version = same output), cost, and avoiding
fabricated numbers. Consequence: the parser schema is the only interface between them.
