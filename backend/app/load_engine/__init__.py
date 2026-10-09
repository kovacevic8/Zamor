"""Deterministic load engine. Pure functions only: no I/O, clock, randomness, LLM or database.

Formulas and their sources are documented in docs/LOAD_MODEL.md.
"""

ENGINE_VERSION = "0.2.0"
"""Version of the deterministic engine, stored with every estimate next to `kb_version`.

Bump it whenever any formula, factor table or aggregation rule changes (docs/LOAD_MODEL.md).
An estimate whose stored `engine_version` or `kb_version` differs from the current ones is
`stale` and gets recomputed.
"""

__all__ = ["ENGINE_VERSION"]
