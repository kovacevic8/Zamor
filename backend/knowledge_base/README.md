# Movement knowledge base

Versioned YAML that maps activities -> movement patterns -> body region x load type weights.
Loaded and cross-validated by `app/knowledge/loader.py`; `tests/test_knowledge_base.py` fails on
any invalid reference, duplicate id or alias collision.

## Files
- `version.yaml` — semver of the whole KB. Stored with every load estimate (`kb_version`).
- `body_regions.yaml`, `load_types.yaml`, `movement_patterns.yaml` — controlled vocabularies.
- `activities/*.yaml` — one file per sport family.
- `structures.yaml` — muscles, tendons, fascia and ligaments per region, with base shares (KB 0.6.0; see "Structures" below).
- `body_areas.yaml` — the 18 pain-log body areas and the region -> area mapping (KB 0.7.0). Not load regions: nothing here feeds an estimate. Area ids are permanent.
- `sites.yaml` — joint, tendon and bone sites described by counts of what was logged (KB 0.7.0; see "Sites" below).
- `CHANGELOG.md` — one entry per version.

## Activity fields
| field | meaning |
|---|---|
| `id` | lowercase snake_case, unique across all files |
| `name`, `aliases` | what athletes say; aliases are matched after lowercasing and stripping punctuation. Aliases must be unique across the KB. Avoid ambiguous aliases like "sets". |
| `sport`, `kind` | enums from `app/schemas/common.py` |
| `base_unit` | `minutes` (uses duration), `sets` (uses the number of sets; every strength entry from KB 0.7.0), `reps` (uses sets x reps; no entry uses it since KB 0.7.0), or `count` (uses count, e.g. serves) |
| `unit_scale` | converts one base unit to a coarse equivalent of 1 minute of moderate work |
| `movement_patterns` | ids from `movement_patterns.yaml` |
| `regions` | `region_id: {load_type: weight}`; weights in [0, 1] express *relative* demand, not force |
| `mapping_confidence` | `low` / `moderate` / `high` — feeds the confidence of every estimate |
| `evidence` | list of `{type: expert_estimate|literature|measurement, note, citation?}` |
| `dominant_side_share` | optional, in [0.5, 1.0]: share of the entry's upper-limb exposure (`shoulder`, `upper_arm`, `elbow`, `forearm_wrist`, `hand`; `upper_arm` and `hand` from KB 0.5.0) attributed to the dominant side (0.5 = symmetric, 1.0 = dominant side only). Only allowed when `regions` contains at least one of those regions (the loader rejects it otherwise). Omit (null) for bilateral or unknown actions. Coarse steps of 0.05; expert estimate pending sport-scientist review. Consumed by the engine's side split (`docs/LOAD_MODEL.md` section 8). |

## Structures (KB 0.6.0)
**Every share and factor here is an expert estimate, not yet reviewed by a sport scientist. No
validated method exists for splitting training load between the muscles of a region.** They are
relative shares of an estimate, not forces. How the engine uses them: `docs/LOAD_MODEL.md`
section 13.

`structures.yaml` lists every structure shown on the Detailed 3D view. Ids, names, kinds and
regions are the contract with the anatomy model (`tools/anatomy/structures.json`); structure ids
are permanent, like region ids.

| field | meaning |
|---|---|
| `id`, `name` | as in the anatomy model |
| `kind` | `muscle`, `tendon`, `fascia` or `ligament` |
| `region` | a `body_regions.yaml` id; never `whole_body`. Every other region has at least one structure. |
| `base_share` | the structure's share of its region's estimate, in (0, 1]. The shares of one region sum to 1.0. |
| `share_basis` | `volume`: a muscle, in proportion to `volume_cm3` over the part of the region that is not hand-set (4 decimals; the rounding remainder goes to the region's largest muscle). `expert_estimate`: hand-set in steps of 0.1. |
| `volume_cm3` | one side, measured from the anatomy model. Only with `share_basis: volume`. |
| `evidence` | required for `expert_estimate`: why the share is hand-set and what it was set to. |

Hand-set, never by volume: a structure drawn by hand on the anatomy model (its volume there is a
placeholder), every tendon, fascia and ligament (volume says nothing about how much force passes
through them), and every structure of a region made mostly of tendon (knee, achilles).

`movement_patterns.yaml` entries may carry `structure_emphasis` (structure id -> factor) and must
then carry `structure_emphasis_evidence`. Factors are 0.5 (involved less than its base share),
1.5 (more) or 2.0 (much more); a structure that is not listed is 1.0. Set a factor only where
well-known functional anatomy supports it, write the reason in the note, and do not cite a study
unless you have verified it (rule 1). A factor moves estimate between the structures of one
region and never changes a region's value.

Adding or changing a structure, a share or a factor is a minor version bump with a CHANGELOG
line, like a weight change (rule 3).

## Sites (KB 0.7.0)
**Expert-set, not yet reviewed by a sport scientist.** `sites.yaml` lists the joint, tendon and
bone sites the app describes with plain counts, because the muscle estimate says nothing about
those tissues. A site is not a load region: nothing here feeds an estimate, a level or a
colour, and no count is a limit. How the engine reads it: `docs/LOAD_MODEL.md` section 15.

| field | meaning |
|---|---|
| `id`, `name` | site id (permanent) and display name |
| `facts[].key`, `label` | fact id within the site, and its plain label |
| `facts[].measure` | `serves_counted`, `serves_estimated`, `sets_played`, `minutes`, `minutes_by_surface`, `distance`, `hard_sets` or `profile_text` |
| `facts[].unit` | `serves`, `sets`, `min` or `m`; required except for `profile_text` |
| `facts[].basis` | `stated` (a count the athlete gave), `estimated` (one labelled estimate from a stated count) or `logged` (summed from the log) |
| `facts[].feeds` | for `minutes`, `minutes_by_surface`, `distance`, `hard_sets`: a list of selectors (`activity_ids`, `movement_patterns`, `kinds`, `sports`). An activity is counted once when it matches any selector; inside a selector every key given must match. |
| `facts[].profile_field` | for `profile_text`: `handedness` or `backhand` |

The file carries its own `evidence` note. The loader rejects an unknown activity id or movement
pattern, a duplicate site id or fact key, an empty selector, and a measure with the wrong
fields. Adding or changing a site, a fact or a selector is a minor version bump with a
CHANGELOG line.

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
6. **Region ids are permanent.** Stored estimates and soreness entries reference them, so an id is
   never renamed or removed; change the display name instead (KB 0.5.0: `ankle_foot` is shown as
   "Ankle" and the foot has its own id `foot`).
7. **v0.5.0 status: the five regions added for whole-body coverage (`neck`, `upper_arm`, `hand`,
   `shin`, `foot`) and every weight on them are unvalidated expert estimates pending a
   sport-scientist review.** Weights are not normalised: adding a region to an entry does not
   change the entry's other regions. When part of a region's meaning moves to a new region (as
   `ankle_foot` impact did to `foot`), share the old weight between the two so their sum stays
   the same, and say so in the CHANGELOG.
8. **v0.6.0 status: every structure share (`structures.yaml`) and every `structure_emphasis`
   factor (`movement_patterns.yaml`) is an unvalidated expert estimate pending a sport-scientist
   review.** No validated method exists for splitting load between the muscles of a region.
