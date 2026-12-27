"""Deterministic load engine. Pure functions only: no I/O, clock, randomness, LLM or database.

Formulas and their sources are documented in docs/LOAD_MODEL.md.
"""

# bump this every time I change a formula or a table, otherwise old results never get recalculated
ENGINE_VERSION = "0.8.0"
"""Version of the deterministic engine, stored with every estimate next to `kb_version`.

Bump it whenever any formula, factor table, aggregation rule or output shape changes
(docs/LOAD_MODEL.md section 6.1). An estimate whose stored `engine_version` or `kb_version`
differs from the current ones is `stale` and gets recomputed.
"""

__all__ = ["ENGINE_VERSION"]
