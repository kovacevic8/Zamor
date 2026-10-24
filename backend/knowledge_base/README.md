# Movement knowledge base

Versioned YAML that maps activities -> movement patterns -> body region x load type weights.
Loaded and cross-validated by `app/knowledge/loader.py`; `tests/test_knowledge_base.py` fails on
any invalid reference, duplicate id or alias collision.

## Files
- `version.yaml` — semver of the whole KB. Stored with every load estimate (`kb_version`).
- `body_regions.yaml`, `load_types.yaml`, `movement_patterns.yaml` — controlled vocabularies.
- `activities/*.yaml` — one file per sport family.
- `CHANGELOG.md` — one entry per version.

## Activity fields
| field | meaning |
|---|---|
| `id` | lowercase snake_case, unique across all files |
| `name`, `aliases` | what athletes say; aliases are matched after lowercasing and stripping punctuation. Aliases must be unique across the KB. Avoid ambiguous aliases like "sets". |
| `sport`, `kind` | enums from `app/schemas/common.py` |
| `base_unit` | `minutes` (uses duration), `reps` (uses sets x reps), or `count` (uses count, e.g. serves) |
| `unit_scale` | converts one base unit to a coarse equivalent of 1 minute of moderate work |
| `movement_patterns` | ids from `movement_patterns.yaml` |
| `regions` | `region_id: {load_type: weight}`; weights in [0, 1] express *relative* demand, not force |
| `mapping_confidence` | `low` / `moderate` / `high` — feeds the confidence of every estimate |
| `evidence` | list of `{type: expert_estimate|literature|measurement, note, citation?}` |
| `dominant_side_share` | optional, in [0.5, 1.0]: share of the entry's shoulder/elbow/forearm_wrist exposure attributed to the dominant side (0.5 = symmetric, 1.0 = dominant side only). Only allowed when `regions` contains at least one of `shoulder`, `elbow`, `forearm_wrist` (the loader rejects it otherwise). Omit (null) for bilateral or unknown actions. Coarse steps of 0.05; expert estimate pending sport-scientist review. Consumed by the engine's side split (`docs/LOAD_MODEL.md` section 8). |

## Rules
1. Never fabricate citations. Without a specific, verified source use `type: expert_estimate`.
2. Keep weights coarse (steps of 0.2). They are placeholders until calibrated (see `docs/LOAD_MODEL.md`).
3. Every change bumps `version.yaml` (new entry or weight change = minor, typo = patch) and adds a
   CHANGELOG line.
4. **v0.2.0 status: every entry (including `dominant_side_share`) is an unvalidated expert estimate.** Before marketing any
   load feature, have a qualified sport scientist review the tennis entries.
5. **v0.4.0 status: the new sport files (running, soccer, basketball, baseball/softball, swimming,
   golf, volleyball) are unvalidated expert estimates pending a sport-scientist review.** Their
   evidence notes record intended `dominant_side_share` values that are not set because the engine
   applies side splits to tennis entries only (`docs/LOAD_MODEL.md` section 8.2).
