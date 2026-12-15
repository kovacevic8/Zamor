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
- For soreness and pain, show one fixed sentence that suggests a qualified professional, without
  naming a condition or a cause, together with the reason in the athlete's own terms (rules
  below). The sentence is never shown without a reason and a reason is never a severity label.
- Run AI-generated user-facing text through `app/safety/language.py`; on violation, show
  `SAFE_FALLBACK` plus the underlying data.

## When the "may be worth having checked" sentence is shown

Changed 2026-12-04 (medical and biomechanics review, package H); it replaces "pain rated 7 or
more, or on 3 consecutive days". The sentence, exactly:

> This may be worth having checked by a qualified professional, such as a physio or doctor.
> Zamor can't tell you what is causing it.

It is shown per body area and side, with one or more reasons. Every reason repeats something the
athlete logged; none is a judgement about the athlete. Rules in
`backend/app/services/soreness.py` (`reason_codes`), fixed texts in `REASON_TEXT`:

| Reason shown | Rule (same body area and side) |
|---|---|
| "You said it stopped or changed your training." | In the last 14 days the athlete answered "did less or changed it" or "could not train" on 2 or more entries, or "could not train" once |
| "You ticked: woke me at night." (and one line for each other tick: hurts to walk on; swollen; locks, catches or gives way; numbness, tingling or weakness; started with a specific moment) | That tick on any entry in the last 14 days |
| "Logged on 3 or more days this week." | Pain entries on 3 or more of the last 7 days, consecutive or not |
| "Logged for more than 3 weeks." | 3 or more pain entries in the last 42 days, first and last more than 21 days apart, the last within 14 days |
| "You rated it 7 or more." | A pain entry rated 7 or more in the last 7 days; kept only as a backstop and worded as the athlete's own rating |

Soreness entries count only through the ticks and the training answer. Illness notes show the
same sentence when the athlete ticked fever, chest symptoms or breathless at rest, with the
reason "You ticked: fever." (and so on); an illness note records symptoms, never a cause.

A viewer with the `soreness` grant sees the same sentence and reasons, never the note. The lead-in
of a shared view carries the reason, not a severity. Pain is logged on body areas, never drawn
on the muscle estimate.

## Static safety notes (the only places the product tells an athlete to act)

Two fixed texts, in `backend/app/safety/notes.py`, served by `GET /safety-info` and rendered
verbatim. They are not triggered by a score, a rating or a rule, and they name no condition.
Zamor's own wording, not copied from any published tool.

- `head_knock`, shown when an entry's body area is `head`: "After a knock to the head: neck pain,
  double vision, weakness or tingling in arms or legs, a severe or worsening headache, a seizure,
  passing out, repeated vomiting, or growing confusion are reasons to get urgent medical help.
  After any knock to the head with symptoms, sports medicine guidance is to stop activity until
  assessed by a doctor."
- `exertion_symptoms`, a standing note on the log sheet: "During exercise: chest pain or
  pressure, fainting or nearly fainting, a racing or irregular heartbeat, or breathlessness far
  beyond the effort are reasons to stop and get medical assessment."

Nowhere else does the product tell the athlete to act: the guidance sentence above only says
something "may be worth having checked", and no reason text, AI text or other copy gives an
instruction. Both texts pass the checker below
unchanged, so the checker has **no exemption** for them (`tests/test_safety_notes.py` pins the
exact text and asserts the checker carries no allowlist). Changing a word is a safety-reviewed
change. The wording has not been reviewed by a clinician yet; that review is a launch item.

## Other health-log rules

- Check-in comparisons ("above / below / about your usual", "not enough days yet") describe the
  athlete's own entries: one standard deviation of their own 28 days, at least 14 logged days.
  Never an alert, never a summed score, never a comparison with anyone else.
- Hours slept: the athlete's own numbers and means. No target and no recommended amount.
- A health-problem record has no field for a cause or a condition name. A measurement is shown
  as entered: no threshold, band or colour.
- Illness notes, health-problem records and measurements are owner-only: no grant, guardian link
  or team role exposes them.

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
  notes, a match's opponent level). The pain log's side, ticks, training answer and guidance
  reasons are fixed values, not free text, and travel with the `soreness` grant; `sleep_hours`
  travels with `wellness`; free text is the `journal` category, not shareable in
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
