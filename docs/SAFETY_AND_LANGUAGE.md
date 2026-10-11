# Safety, language and privacy rules

AthleteOS is a training-information product, not a medical device. These rules apply to UI copy,
prompts, AI outputs, marketing text in the repo, and example data.

## Never
- Diagnose ("you have tendinitis"), predict injury ("high injury risk"), or promise prevention.
- Give medication or treatment advice.
- Use alarm framing ("danger zone", red "risk" meters).
- Show load as exact physiology. Always "Estimated ... (AU)".

## Always
- Describe load relative to the athlete's own history ("about 40% above your 4-week average").
- Use "estimated", "associated with", "coincided with", "worth reviewing".
- Show confidence and source; show assumptions; cite the sessions an AI answer relies on.
- For pain that is severe (>= 7/10) or persists (3+ consecutive days, same region), suggest talking
  to a qualified professional, without naming a condition.
- Run AI-generated user-facing text through `app/safety/language.py`; on violation, show
  `SAFE_FALLBACK` plus the underlying data.

## Checker rules (`backend/app/safety/language.py`)
The checker is a backstop behind the prompts. Matching is case-insensitive on word boundaries.
Rules are checked in this order; a match inside a span an earlier rule already reported is not
reported twice ("you have a tear" is one `diagnosis`).

| Rule | Flags |
|---|---|
| `diagnosis` | "diagnose/diagnosis/...", "you (likely/probably) have (a/an) tear/fracture/sprain/strain/tendinopathy/tendinitis/tendonitis/stress fracture/impingement" |
| `injury_prediction` | "injury risk", "injury-risk", "risk of (an) injury/injuries", "will/going to/likely to (get) injure(d)/injury" |
| `prevention_promise` | "prevent(s)/guarantee(s)/eliminate(s)" + up to two words + "injury/injuries" |
| `treatment_advice` | "take/prescribe/dose of" + ibuprofen, NSAID(s), painkiller(s), medication, steroid(s) |
| `danger_zone` | "danger zone", "red zone" |
| `overtraining` | any word starting with "overtrain" (overtraining, overtrained) |
| `risk_framing` | "at risk", "high risk", "higher risk", "increased risk", "elevated risk" |
| `condition_name` | standalone tendinitis, tendonitis, tendinopathy, stress fracture(s), impingement; "tear" only as a noun after "a"/"the" (optionally "muscle"/"ligament" in between) |
| `alarm` | "danger", "dangerous" |
| `advice` | "you should" |

Deliberately not flagged:
- "strain" and "sprain" on their own. "Strain" is a load metric (Foster weekly strain, shown as
  AU) and "sprain" appears in neutral history notes; both are still caught after "you have".
- "tear" as a verb ("tore through the set", "tear up the court") and "tears".
- "risk" without one of the listed qualifiers (e.g. "risky drop shot"); "over ... training".

Every rule has positive and negative cases in `backend/tests/test_safety_language.py`. Adding a
rule means re-running the gold set and the copy scan (`backend/tests/test_safety_copy.py`); any
approved copy it trips is reported, never silently allowed.

## Privacy
- Default private. Sharing is per data category, per grantee, revocable (Phase 5).
- Every read of another athlete's data goes through one gate,
  `backend/app/core/permissions.py` `authorize()`: default deny, `404` (never `403`) on any
  denial, an append-only access-log row on every allowed read (the athlete sees "who viewed
  what"). New shared read paths must call it; there is no other way to read someone else's rows.
- Shared payloads carry no free text (session notes and original text, check-in and soreness
  notes, a match's opponent level); free text is the `journal` category, not shareable in
  Phase 5.
- Sharing copy never pressures: "Sharing is always your choice; a coach can never require it."
- Wellness, soreness/pain, journal and menstrual-cycle data are never included in coach views
  without an explicit grant for that category.
- No sharing with sponsors or across organizations. No selling data.
- Export and deletion must remain possible for every table that stores athlete data (Phase 6).
- Logs contain ids, never athlete text or health-adjacent values.

## Minors (13–17)
- Under-13 signup blocked until a verified guardian-consent flow exists.
- No adult access to a minor's data without a guardian grant; no private coach–minor messaging.
  Enforced in `authorize()`: a minor's coach / S&C / physio grant needs approval from a guardian
  with an active, verified link at the time of each read; a guardian link alone exposes nothing;
  at 18 guardian links end and grants are flagged for review. No messaging routes exist
  (route inventory test).
- No weight-loss, calorie-restriction or body-composition targets for minors.

This is product policy, not legal advice. Before launch, have counsel review COPPA, GDPR/UK GDPR,
FERPA/NCAA contexts, HIPAA applicability when clinicians use the product, and FDA
general-wellness positioning.
